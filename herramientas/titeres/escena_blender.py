"""Arma y renderiza en Blender una escena de títeres a partir de manifiesto.json.

Corre dentro de Blender, sin pantalla:
  blender -b --factory-startup -P escena_blender.py -- <titeres/<lamina>> [--muestras S] [--solo-cuadros a,b] [--salida DIR]

Cada pieza es un plano con su textura (emisión pura: el gris del grabado sale tal cual),
colgado de un hueso de un esqueleto 2D con los huesos en las articulaciones. Los
movimientos son funciones reutilizables que escriben keyframes cuadro por cuadro.

Optimización: solo se renderiza el recuadro que contiene algo que se mueve (render
border); animar.py lo pega sobre base.png. Los cuadros se numeran con el cuadro del
video: render/f<NNNNN>.png, y render/meta.json describe tramos y recuadro.
"""
import bpy, json, math, sys, time
from pathlib import Path

args = sys.argv[sys.argv.index("--") + 1:]
D = Path(args[0]).resolve()
opt = dict(zip(args[1::2], args[2::2])) if len(args) > 1 else {}
M = json.loads((D / "manifiesto.json").read_text(encoding="utf-8"))
PX = 0.01
W, H, K = M["ancho"], M["alto"], M["escala"]
FPS = M["fps"]
TRAMOS = [(int(round(a * FPS)), int(round(b * FPS))) for a, b in M["tramos"]]
if "--solo-cuadros" in opt:
    a, b = map(int, opt["--solo-cuadros"].split(",")); TRAMOS = [(a, b)]


def mundo(x, y, z=0.0):
    return ((x - W / 2) * PX, (H / 2 - y) * PX, z)


def ruido(t, semilla, octavas=3):
    """Ruido suave 1D (suma de senos con fases fijas): orgánico y sin loop visible."""
    v, a, f = 0.0, 1.0, 1.0
    for o in range(octavas):
        ph = (semilla * 12.9898 + o * 78.233) % 6.283
        v += a * math.sin(t * f * 1.37 + ph) * math.cos(t * f * 0.61 + ph * 0.7)
        a *= 0.5; f *= 2.13
    return v / 1.75


class Azar:
    def __init__(self, s): self.s = (s * 2654435761) & 0x7FFFFFFF or 1
    def __call__(self):
        self.s = (1103515245 * self.s + 12345) & 0x7FFFFFFF
        return self.s / 0x7FFFFFFF
    def entre(self, a, b): return a + (b - a) * self()


def suave(u):
    u = min(max(u, 0.0), 1.0); return u * u * (3 - 2 * u)


# ---------------- escena ----------------
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = int(opt.get("--muestras", 6))
sc.cycles.use_denoising = False
sc.cycles.max_bounces = 0
sc.cycles.use_adaptive_sampling = False
sc.render.filter_size = 0.5
sc.render.resolution_x, sc.render.resolution_y = W, H
sc.render.fps = FPS
sc.view_settings.view_transform = "Standard"
sc.view_settings.look = "None"
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "BW"
sc.render.image_settings.compression = 15
sc.world = bpy.data.worlds.new("negro")
cam = bpy.data.objects.new("camara", bpy.data.cameras.new("camara"))
cam.data.type = "ORTHO"; cam.data.ortho_scale = max(W, H) * PX
cam.location = (0, 0, 10); sc.collection.objects.link(cam); sc.camera = cam


def material(nombre, img, luz=False, fijo=False):
    m = bpy.data.materials.new(nombre); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = img
    tex.interpolation = "Closest" if fijo else "Linear"; tex.extension = "CLIP"
    em = nt.nodes.new("ShaderNodeEmission")
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    if luz:
        mul = nt.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"
        nt.links.new(tex.outputs["Alpha"], mul.inputs[0]); mul.inputs[1].default_value = 0.0
        nt.links.new(mul.outputs[0], em.inputs["Strength"])
        add = nt.nodes.new("ShaderNodeAddShader")
        nt.links.new(tr.outputs[0], add.inputs[0]); nt.links.new(em.outputs[0], add.inputs[1])
        nt.links.new(add.outputs[0], out.inputs[0])
        return m, mul.inputs[1]
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(tex.outputs["Color"], em.inputs["Color"])
    nt.links.new(tex.outputs["Alpha"], mix.inputs["Fac"])
    nt.links.new(tr.outputs[0], mix.inputs[1]); nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])
    return m, em.inputs["Strength"]


def plano(nombre, archivo, caja, z, origen=None, luz=False, fijo=False):
    img = bpy.data.images.load(str(D / archivo)); img.alpha_mode = "STRAIGHT"
    x0, y0, x1, y1 = caja
    ox, oy = origen if origen else ((x0 + x1) / 2, (y0 + y1) / 2)
    me = bpy.data.meshes.new(nombre)
    o = mundo(ox, oy)
    vs = [mundo(x, y) for x, y in ((x0, y1), (x1, y1), (x1, y0), (x0, y0))]
    me.from_pydata([(v[0] - o[0], v[1] - o[1], 0) for v in vs], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new()
    for i, c in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))): uv.data[i].uv = c
    ob = bpy.data.objects.new(nombre, me); ob.location = (o[0], o[1], z)
    m, em = material(nombre, img, luz, fijo); me.materials.append(m)
    sc.collection.objects.link(ob)
    return ob, em


plano("base", "base.png", (0, 0, W, H), 0.0, fijo=True)

# esqueleto
arm = None
if M["piezas"]:
    arm_d = bpy.data.armatures.new("esqueleto"); arm = bpy.data.objects.new("esqueleto", arm_d)
    sc.collection.objects.link(arm); bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    for n, p in M["piezas"].items():
        b = arm_d.edit_bones.new(n); x, y, _ = mundo(*p["pivote"])
        b.head = (x, y, 0); b.tail = (x, y + 0.3, 0); b.roll = 0
    for n, p in M["piezas"].items():
        if p["padre"]: arm_d.edit_bones[n].parent = arm_d.edit_bones[p["padre"]]
    bpy.ops.object.mode_set(mode="OBJECT")

piezas = {n: plano(n, f"pieza_{n}.png", p["caja"], 0.01 * p["z"], origen=p["pivote"])[0] for n, p in M["piezas"].items()}
parpados = {}
for n, p in M["parpados"].items():
    x0, y0, x1, y1 = p["caja"]
    zp = M["piezas"][p["pieza"]]["z"] + 0.5 if p["pieza"] in M["piezas"] else 0.5
    parpados[n] = plano(f"parpado_{n}", f"parpado_{n}.png", p["caja"], 0.01 * zp, origen=((x0 + x1) / 2, y0))[0]
luces = [plano(f"luz_{i}", f"luz_{i}.png", L["caja"], 0.08 + 0.001 * i, luz=True, fijo=True)[1] for i, L in enumerate(M["luces"])]
voladores = []
for i, v in enumerate(M["voladores"]):
    t = v["tam"] * 4
    ob, _ = plano(f"volador_{i}", f"volador_{v['tipo']}.png", (0, 0, t, t), 0.1, origen=(t / 2, t / 2))
    voladores.append(ob)

bpy.context.view_layer.update()
def colgar(ob, hueso):
    mw = ob.matrix_world.copy()
    ob.parent = arm; ob.parent_type = "BONE"; ob.parent_bone = hueso
    bpy.context.view_layer.update(); ob.matrix_world = mw
for n, ob in piezas.items(): colgar(ob, n)
for n, ob in parpados.items():
    if M["parpados"][n]["pieza"] in piezas: colgar(ob, M["parpados"][n]["pieza"])

# ---------------- movimientos reutilizables ----------------
rnd = Azar(M["semilla"])
GOLPES = M["golpes"]; REFRANES = M["refranes"]


def reaccion(t, eventos, grados, sube=0.09, baja=2.6, resto=0.55):
    """Respuesta a eventos: sube rápido y vuelve despacio a una fracción `resto`."""
    v = 0.0
    for i, e in enumerate(eventos):
        dt = t - e
        if dt <= 0: continue
        if i == 0 or eventos[i] - eventos[i - 1] > 1.5:
            v = max(v, (1 - math.exp(-dt / sube)) * (resto + (1 - resto) * math.exp(-max(dt - 0.5, 0) / baja)))
        else:
            v += 0.18 * math.exp(-dt / 0.12) * (1 - math.exp(-dt / 0.03))
    return math.radians(grados) * v


def mirar(t, intervalos, grados):
    """Gira hacia un lado durante cada intervalo (p. ej. el cuervo al decir «¡Nunca más!») y vuelve."""
    v = 0.0
    for a, b in intervalos:
        v = max(v, suave((t - a + 0.25) / 0.35) * (1 - suave((t - b - 0.3) / 0.6)))
    return math.radians(grados) * v


def mov_pieza(n, mov, t, fase):
    """Devuelve (rot_z rad, escala_y, dx px, dy px) sumando los movimientos de la pieza."""
    rot, esc_y, dx, dy = 0.0, 1.0, 0.0, 0.0
    for j, m in enumerate(mov):
        tp = m["tipo"]; s = fase + j * 7.1
        if tp == "respirar":
            esc_y *= 1.0 + m.get("amp", 0.005) * (0.5 - 0.5 * math.cos(2 * math.pi * t / m.get("periodo", 4.5) + s))
        elif tp == "cabeceo":
            rot += math.radians(m.get("grados", 1.0)) * ruido(t * m.get("vel", 1.0), 5 + s)
        elif tp == "balanceo":
            rot += math.radians(m.get("grados", 1.0)) * math.sin(2 * math.pi * t / m.get("periodo", 5.0) + s) * (0.8 + 0.2 * ruido(t * 0.3, s))
        elif tp == "aleteo":
            rot += math.radians(m.get("grados", 10)) * math.sin(2 * math.pi * m.get("hz", 2.0) * t + s)
        elif tp == "deriva":
            px = m.get("px", [3, 1]); per = m.get("periodo", 12.0)
            dx += px[0] * K * (math.sin(2 * math.pi * t / per + s) * 0.7 + 0.3 * ruido(t * 0.2, s))
            dy += px[1] * K * (math.cos(2 * math.pi * t / per * 0.8 + s) * 0.7 + 0.3 * ruido(t * 0.2, s + 3))
        elif tp == "reaccion":
            ev = GOLPES if m.get("evento", "golpes") == "golpes" else [r[0] for r in REFRANES]
            rot += reaccion(t, ev, m.get("grados", 4.0), baja=m.get("baja", 2.6), resto=m.get("resto", 0.55))
        elif tp == "mirar":
            rot += mirar(t, REFRANES if m.get("evento", "refranes") == "refranes" else [], m.get("grados", 8.0))
    return rot, esc_y, dx, dy


def tiempos_parpadeo(intervalo, extra, t_fin):
    ts, t = list(extra), rnd.entre(0.3, intervalo[1])
    while t < t_fin:
        ts.append(t); t += rnd.entre(*intervalo)
        if rnd() < 0.18: ts.append(t - 0.32)
    return sorted(ts)


def parpado(t, ts, dura=0.14):
    v = 0.0
    for s in ts:
        d = t - s
        if 0 <= d < dura * 0.4: v = max(v, d / (dura * 0.4))
        elif dura * 0.4 <= d < dura: v = max(v, 1 - (d - dura * 0.4) / (dura * 0.6))
    return v


def intensidad(tipo, t, s):
    if tipo == "llama":
        return 0.5 + 0.22 * ruido(t * 1.3, 11 + s) + 0.12 * ruido(t * 7.0, 23 + s) + 0.06 * math.sin(t * 31.0 + s)
    if tipo == "brasas":
        return 0.55 + 0.3 * ruido(t * 0.45, 13 + s) + 0.12 * max(0, ruido(t * 3.1, 29 + s))
    if tipo == "luna":
        return 0.75 + 0.2 * ruido(t * 0.12, 17 + s)
    return 0.5 + 0.3 * ruido(t * 0.3, s)        # "brillo": resplandor sobrenatural, lento


def cruces(v, t0, t1, idx):
    """Planifica cruces de un volador por su zona: (inicio, duración, sentido, altura, curva)."""
    r = Azar(M["semilla"] * 31 + idx); cs = []
    t = t0 + r.entre(0.5, v.get("cada", [6, 12])[0])
    x0, y0, x1, y1 = v["zona"]
    while t < t1:
        dur = (x1 - x0) / (v.get("vel", 60) * K) * r.entre(0.8, 1.25)
        cs.append((t, dur, 1 if r() < 0.5 else -1, r.entre(0.15, 0.85), r.entre(-0.15, 0.15)))
        t += dur + r.entre(*v.get("cada", [6, 12]))
    return cs


t_total = max(b for a, b in TRAMOS) / FPS
golpe_extra = [GOLPES[0] + 0.12, GOLPES[0] + 0.5] if GOLPES else []
t_parp = {n: tiempos_parpadeo(p["intervalo"], golpe_extra, t_total) for n, p in M["parpados"].items()}
fases = {n: rnd.entre(0, 6.28) for n in M["piezas"]}
plan_cruces = [cruces(v, min(a for a, b in TRAMOS) / FPS, t_total, i) if v.get("modo") == "cruzar" else [] for i, v in enumerate(M["voladores"])]
pb = arm.pose.bones if arm else {}
for b in (arm.pose.bones if arm else []): b.rotation_mode = "XYZ"
bocas = {p["pieza"]: p for p in M["bocas"].values()}

t0 = time.time()
for fa, fb in TRAMOS:
    for f in range(fa, fb + 1):
        t = f / FPS
        for n, p in M["piezas"].items():
            rot, ey, dx, dy = mov_pieza(n, p["mov"], t, fases[n])
            bo = bocas.get(n)
            if bo:
                v = bo["env"].get(str(f), 0.0)
                dy -= bo["abre_px"] * v; rot -= math.radians(bo["grados"]) * v
            b = pb[n]
            b.rotation_euler = (0, 0, rot); b.scale = (1, ey, 1); b.location = (dx * PX, dy * PX, 0)
            for prop in ("rotation_euler", "scale", "location"): b.keyframe_insert(prop, frame=f)
        for n, ob in parpados.items():
            c = parpado(t, t_parp[n])
            ob.scale = (1, max(c, 0.001), 1); ob.hide_render = c < 0.02
            ob.keyframe_insert("scale", frame=f); ob.keyframe_insert("hide_render", frame=f)
        for i, (L, inp) in enumerate(zip(M["luces"], luces)):
            inp.default_value = L["fuerza"] * intensidad(L["tipo"], t, i * 5)
            inp.keyframe_insert("default_value", frame=f)
        for i, (v, ob) in enumerate(zip(M["voladores"], voladores)):
            fl = abs(math.sin(t * 2 * math.pi * v.get("aleteo_hz", 9.7) + i))
            if v.get("modo") == "rondar":
                cx, cy = v["centro"]; rx, ry = v["radio"]
                x = cx + rx * ruido(t * 0.9, 31 + i) * 1.3 + rx * 0.35 * math.sin(t * 5.1 + i)
                y = cy + ry * ruido(t * 0.8, 47 + i) * 1.3 + ry * 0.3 * math.sin(t * 6.3 + 1 + i)
                vis = True
            else:
                x0, y0, x1, y1 = v["zona"]; x, y, vis = -9999, -9999, False
                for (ts, dur, sen, alt, cur) in plan_cruces[i]:
                    u = (t - ts) / dur
                    if 0 <= u <= 1:
                        uu = u if sen > 0 else 1 - u
                        x = x0 + (x1 - x0) * uu
                        y = y0 + (y1 - y0) * (alt + cur * math.sin(math.pi * u) + 0.03 * math.sin(t * 3.3))
                        vis = True
            wx, wy, _ = mundo(x, y)
            ob.location = (wx, wy, 0.1); ob.hide_render = not vis
            ob.scale = (0.25 + 0.75 * fl, 1 if v["tipo"] == "polilla" else 0.6 + 0.4 * fl, 1)
            ob.rotation_euler = (0, 0, 0.5 * ruido(t * 2, 59 + i) if v["tipo"] == "polilla" else 0.08 * ruido(t, 61 + i))
            for prop in ("location", "scale", "rotation_euler", "hide_render"): ob.keyframe_insert(prop, frame=f)

for owner in list(bpy.data.objects) + [m.node_tree for m in bpy.data.materials if m.node_tree]:
    ad = owner.animation_data
    if ad and ad.action:
        for fc in getattr(ad.action, "fcurves", []):
            for kp in fc.keyframe_points: kp.interpolation = "CONSTANT"
        try:   # Blender 4.4+: acciones por capas
            for layer in ad.action.layers:
                for strip in layer.strips:
                    for bag in strip.channelbags:
                        for fc in bag.fcurves:
                            for kp in fc.keyframe_points: kp.interpolation = "CONSTANT"
        except AttributeError:
            pass

# ---------------- recuadro que se mueve ----------------
cajas = []
mg = 10 * K
for p in M["piezas"].values():
    x0, y0, x1, y1 = p["caja"]; cajas.append((x0 - mg, y0 - mg, x1 + mg, y1 + mg))
for p in M["parpados"].values(): cajas.append(tuple(p["caja"]))
for L in M["luces"]: cajas.append(tuple(L["caja"]))
for v in M["voladores"]:
    t4 = v["tam"] * 3
    if v.get("modo") == "rondar":
        cx, cy = v["centro"]; rx, ry = v["radio"]
        cajas.append((cx - 2 * rx - t4, cy - 2 * ry - t4, cx + 2 * rx + t4, cy + 2 * ry + t4))
    else:
        x0, y0, x1, y1 = v["zona"]; cajas.append((x0 - t4, y0 - t4, x1 + t4, y1 + t4))
bx0 = max(0, int(min(c[0] for c in cajas))); by0 = max(0, int(min(c[1] for c in cajas)))
bx1 = min(W, int(max(c[2] for c in cajas))); by1 = min(H, int(max(c[3] for c in cajas)))
sc.render.use_border = True; sc.render.use_crop_to_border = True
sc.render.border_min_x, sc.render.border_max_x = bx0 / W, bx1 / W
sc.render.border_min_y, sc.render.border_max_y = 1 - by1 / H, 1 - by0 / H
print(f"animación armada en {time.time() - t0:.1f} s; recuadro {bx1 - bx0}x{by1 - by0} de {W}x{H}; "
      f"{sum(b - a + 1 for a, b in TRAMOS)} cuadros", flush=True)

out = Path(opt.get("--salida", D / "render")).resolve(); out.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=str(D / "escena.blend"))
t0 = time.time()
for fa, fb in TRAMOS:
    sc.frame_start, sc.frame_end = fa, fb
    sc.render.filepath = str(out / "f#####")
    bpy.ops.render.render(animation=True)
dt = time.time() - t0
n = sum(b - a + 1 for a, b in TRAMOS)
# el recorte real lo da el primer cuadro (Blender redondea el recuadro a píxeles)
meta = dict(motor="blender", segundos_render=round(dt, 1), ms_por_cuadro=round(1000 * dt / n), fps=FPS, tramos=TRAMOS, recuadro=[bx0, by0, bx1, by1], ancho=W, alto=H, s_por_cuadro=round(dt / n, 2))
(out / "meta.json").write_text(json.dumps(meta, indent=1))
print(f"RENDER {n} cuadros en {dt:.0f} s ({dt / n:.2f} s/cuadro) -> {out}", flush=True)
