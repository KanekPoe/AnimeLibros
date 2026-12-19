"""Arma y renderiza en Blender una escena de títeres a partir de manifiesto.json.

Corre dentro de Blender, sin pantalla:
  blender -b --factory-startup -P escena_blender.py -- <carpeta titeres/<lamina>> [--cuadros N] [--muestras S]

Cada pieza es un plano con su textura (emisión pura: el gris del grabado sale tal cual)
colgado de un hueso de un esqueleto 2D; los huesos están en las articulaciones (cuello,
cintura, mandíbula...). Los movimientos son funciones de Python reutilizables
(respirar, cabeceo, sobresalto, parpadeo, boca, llama, polilla) que escriben
keyframes cuadro por cuadro. Salida: render/f0000.png ... y render/meta.json.
"""
import bpy, json, math, sys, time
from pathlib import Path
from mathutils import Matrix

args = sys.argv[sys.argv.index("--") + 1:]
D = Path(args[0]).resolve()
opt = dict(zip(args[1::2], args[2::2])) if len(args) > 1 else {}
M = json.loads((D / "manifiesto.json").read_text(encoding="utf-8"))
PX = 0.01                      # 1 px (a escala) = 0.01 unidades
W, H = M["ancho"], M["alto"]
FPS = M["fps"]
N = int(opt.get("--cuadros", round((M["tramo"][1] - M["tramo"][0]) * FPS)))


def mundo(x, y, z=0.0):
    """px de la imagen (origen arriba a la izquierda) -> coordenadas del mundo (y hacia arriba)."""
    return ((x - W / 2) * PX, (H / 2 - y) * PX, z)


# ---------------- utilidades deterministas ----------------
def ruido(t, semilla, octavas=3):
    """Ruido suave 1D (suma de senos con fases fijas): movimiento orgánico sin loop visible."""
    v, a, f = 0.0, 1.0, 1.0
    for o in range(octavas):
        ph = (semilla * 12.9898 + o * 78.233) % 6.283
        v += a * math.sin(t * f * 1.37 + ph) * math.cos(t * f * 0.61 + ph * 0.7)
        a *= 0.5; f *= 2.13
    return v / 1.75


class Azar:
    def __init__(self, s): self.s = s & 0xFFFFFFFF
    def __call__(self):
        self.s = (1103515245 * self.s + 12345) & 0x7FFFFFFF
        return self.s / 0x7FFFFFFF
    def entre(self, a, b): return a + (b - a) * self()


# ---------------- escena ----------------
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = int(opt.get("--muestras", 8))
sc.cycles.use_denoising = False
sc.cycles.max_bounces = 0
sc.render.filter_size = 0.5
sc.render.resolution_x, sc.render.resolution_y = W, H
sc.render.fps = FPS
sc.frame_start, sc.frame_end = 0, N - 1
sc.view_settings.view_transform = "Standard"
sc.view_settings.look = "None"
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "BW"
sc.render.threads_mode = "AUTO"
sc.world = bpy.data.worlds.new("negro")

cam = bpy.data.objects.new("camara", bpy.data.cameras.new("camara"))
cam.data.type = "ORTHO"; cam.data.ortho_scale = max(W, H) * PX
cam.location = (0, 0, 10); sc.collection.objects.link(cam); sc.camera = cam


def material(nombre, img, fuerza=1.0, luz=False, fijo=False):
    """Emisión pura con transparencia. luz=True suma (brillo de lámpara) en vez de tapar.
    fijo=True muestrea píxel a píxel (planos que no giran: nitidez idéntica al grabado)."""
    m = bpy.data.materials.new(nombre); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = img
    tex.interpolation = "Closest" if fijo else "Linear"; tex.extension = "CLIP"
    em = nt.nodes.new("ShaderNodeEmission"); em.inputs["Strength"].default_value = fuerza
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    if luz:
        # luz aditiva: lo de atrás pasa entero y se le suma emisión proporcional al alfa
        mul = nt.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"
        nt.links.new(tex.outputs["Alpha"], mul.inputs[0]); mul.inputs[1].default_value = 1.0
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


def plano(nombre, archivo, caja, z, origen=None, fuerza=1.0, luz=False, fijo=False):
    """Plano con la imagen en su caja (px). `origen` (px) es su punto de giro."""
    img = bpy.data.images.load(str(D / archivo)); img.alpha_mode = "STRAIGHT"
    x0, y0, x1, y1 = caja
    ox, oy = origen if origen else ((x0 + x1) / 2, (y0 + y1) / 2)
    me = bpy.data.meshes.new(nombre)
    vs = [mundo(x, y) for x, y in ((x0, y1), (x1, y1), (x1, y0), (x0, y0))]
    o = mundo(ox, oy)
    me.from_pydata([(v[0] - o[0], v[1] - o[1], 0) for v in vs], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(); 
    for i, c in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))): uv.data[i].uv = c
    ob = bpy.data.objects.new(nombre, me); ob.location = (o[0], o[1], z)
    m, em = material(nombre, img, fuerza, luz, fijo); me.materials.append(m)
    sc.collection.objects.link(ob)
    return ob, em


# fondo (lámina con huecos rellenados)
plano("base", "base.png", (0, 0, W, H), 0.0, fijo=True)

# esqueleto: un hueso por pieza, en su pivote; jerarquía según el manifiesto
arm_d = bpy.data.armatures.new("esqueleto"); arm = bpy.data.objects.new("esqueleto", arm_d)
sc.collection.objects.link(arm); bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="EDIT")
for n, p in M["piezas"].items():
    b = arm_d.edit_bones.new(n); x, y, _ = mundo(*p["pivote"])
    b.head = (x, y, 0); b.tail = (x, y + 0.3, 0); b.roll = 0
for n, p in M["piezas"].items():
    if p["padre"]: arm_d.edit_bones[n].parent = arm_d.edit_bones[p["padre"]]
bpy.ops.object.mode_set(mode="OBJECT")

piezas = {}
for n, p in M["piezas"].items():
    ob, _ = plano(n, f"pieza_{n}.png", p["caja"], 0.01 * p["z"], origen=p["pivote"])
    piezas[n] = ob
parpados = {}
for n, p in M["parpados"].items():
    x0, y0, x1, y1 = p["caja"]
    ob, _ = plano(f"parpado_{n}", f"parpado_{n}.png", p["caja"], 0.01 * (M["piezas"][p["pieza"]]["z"] + 0.5), origen=((x0 + x1) / 2, y0))
    parpados[n] = (ob, p["pieza"])
halo, em_halo = plano("halo", "halo.png", (0, 0, W, H), 0.08, luz=True, fijo=True)
brillo, em_brillo = plano("brillo", "brillo.png", (0, 0, W, H), 0.09, luz=True, fijo=True)
pol = M["polilla"]; t = pol["tam"] * 4
polilla, _ = plano("polilla", "polilla.png", (0, 0, t, t), 0.1, origen=(t / 2, t / 2))

# colgar cada plano de su hueso conservando su posición
bpy.context.view_layer.update()
def colgar(ob, hueso):
    mw = ob.matrix_world.copy()
    ob.parent = arm; ob.parent_type = "BONE"; ob.parent_bone = hueso
    bpy.context.view_layer.update(); ob.matrix_world = mw
for n, ob in piezas.items(): colgar(ob, n)
for n, (ob, pieza) in parpados.items(): colgar(ob, pieza)

# ---------------- movimientos reutilizables ----------------
pb = arm.pose.bones
for b in pb: b.rotation_mode = "XYZ"
MV = M["movimientos"]; rnd = Azar(M["semilla"])
golpes = M["golpes"]


def respirar(t, amp, periodo, fase):
    """Escala vertical suave desde el pivote (cintura)."""
    return 1.0 + amp * (0.5 - 0.5 * math.cos(2 * math.pi * t / periodo + fase))


def sobresalto(t, cuando, grados):
    """Respuesta a un golpe: sube rápido (0.25 s) y vuelve a hundirse lento (soñoliento)."""
    v = 0.0
    if cuando:
        dt = t - cuando[0]
        if dt > 0:
            sube = 1 - math.exp(-dt / 0.09)
            baja = math.exp(-max(dt - 0.5, 0) / 2.6)
            v = sube * (0.55 + 0.45 * baja)
            for g in cuando[1:]:          # cada golpe siguiente da un respingo pequeño
                d2 = t - g
                if d2 > 0: v += 0.18 * math.exp(-d2 / 0.12) * (1 - math.exp(-d2 / 0.03))
    return math.radians(grados) * v


def parpadeos(intervalo, dura, extra=()):
    """Instantes de parpadeo con azar (y parpadeos forzados, p. ej. tras un susto)."""
    ts, t = list(extra), rnd.entre(0.3, intervalo[1])
    while t < N / FPS:
        ts.append(t); t += rnd.entre(*intervalo)
        if rnd() < 0.18: ts.append(t - 0.32)      # a veces, doble parpadeo
    return sorted(ts)


def parpado(t, ts, dura):
    """0 abierto .. 1 cerrado; cierra más rápido de lo que abre, como un párpado real."""
    v = 0.0
    for s in ts:
        d = t - s
        if 0 <= d < dura * 0.4: v = max(v, d / (dura * 0.4))
        elif dura * 0.4 <= d < dura: v = max(v, 1 - (d - dura * 0.4) / (dura * 0.6))
    return v


def llama(t):
    """Temblor de la llama: base lenta + parpadeos rápidos irregulares."""
    return 0.5 + 0.22 * ruido(t * 1.3, 11) + 0.12 * ruido(t * 7.0, 23) + 0.06 * math.sin(t * 31.0)


t_parp = {n: parpadeos(MV["parpadeo"]["intervalo"], MV["parpadeo"]["dura"],
                        extra=[golpes[0] + 0.12, golpes[0] + 0.5] if (n == "narrador" and golpes) else ())
          for n in parpados}
R, C = MV["respirar"], MV["cabeceo"]
boca = M["boca"]; abre = MV["boca"]["abre_px"] * M["escala"] * PX
fases = {n: rnd.entre(0, 6.28) for n in R}
hx, hy, _ = M["lampara"]["halo"]

t0 = time.time()
for f in range(N):
    t = f / FPS
    for n, prm in R.items():
        pb[n].scale = (1.0, respirar(t, prm["amp"], prm["periodo"], fases[n]), 1.0)
        pb[n].keyframe_insert("scale", frame=f)
    cab = pb[C["pieza"]]
    rot = math.radians(C["amp_grados"]) * ruido(t * C["lento"] * 6, 5) + sobresalto(t, golpes, MV["sobresalto"]["grados"])
    cab.rotation_euler = (0, 0, rot); cab.keyframe_insert("rotation_euler", frame=f)
    mand = pb[MV["boca"]["pieza"]]
    v = boca[f] if f < len(boca) else 0.0
    mand.location = (0, -abre * v, 0); mand.rotation_euler = (0, 0, -math.radians(3) * v)
    mand.keyframe_insert("location", frame=f); mand.keyframe_insert("rotation_euler", frame=f)
    for n, (ob, _) in parpados.items():
        c = parpado(t, t_parp[n], MV["parpadeo"]["dura"])
        ob.scale = (1, max(c, 0.001), 1); ob.hide_render = c < 0.02
        ob.keyframe_insert("scale", frame=f); ob.keyframe_insert("hide_render", frame=f)
    l = llama(t)
    em_brillo.default_value = 0.04 + 0.16 * l
    em_halo.default_value = 0.015 + 0.05 * l
    em_brillo.keyframe_insert("default_value", frame=f)
    em_halo.keyframe_insert("default_value", frame=f)
    # polilla: vuelo errático alrededor de la lámpara, aleteo rápido
    cx, cy = pol["centro"]; rx, ry = pol["radio"]
    px_ = cx + rx * ruido(t * 0.9, 31) * 1.3 + rx * 0.35 * math.sin(t * 5.1)
    py_ = cy + ry * ruido(t * 0.8, 47) * 1.3 + ry * 0.3 * math.sin(t * 6.3 + 1)
    x, y, _ = mundo(px_, py_)
    polilla.location = (x, y, 0.1)
    polilla.scale = (0.25 + 0.75 * abs(math.sin(t * 2 * math.pi * 9.7)), 1, 1)
    polilla.rotation_euler = (0, 0, 0.5 * ruido(t * 2, 59))
    for prop in ("location", "scale", "rotation_euler"): polilla.keyframe_insert(prop, frame=f)

# interpolación constante: cada cuadro es exactamente lo calculado
for ob in list(bpy.data.objects) + list(bpy.data.materials):
    ad = getattr(ob, "animation_data", None) or (ob.node_tree.animation_data if hasattr(ob, "node_tree") and ob.node_tree else None)
    acts = []
    if getattr(ob, "animation_data", None) and ob.animation_data.action: acts.append(ob.animation_data.action)
    if hasattr(ob, "node_tree") and ob.node_tree and ob.node_tree.animation_data and ob.node_tree.animation_data.action:
        acts.append(ob.node_tree.animation_data.action)
    for act in acts:
        for fc in getattr(act, "fcurves", []):
            for kp in fc.keyframe_points: kp.interpolation = "CONSTANT"
print(f"animación armada en {time.time() - t0:.1f} s; render de {N} cuadros {W}x{H}", flush=True)

out = D / "render"; out.mkdir(exist_ok=True)
sc.render.filepath = str(out / "f")
bpy.ops.wm.save_as_mainfile(filepath=str(D / "escena.blend"))
t0 = time.time()
bpy.ops.render.render(animation=True)
dt = time.time() - t0
(out / "meta.json").write_text(json.dumps(dict(t0=M["tramo"][0], fps=FPS, cuadros=N, ancho=W, alto=H,
                                                 s_por_cuadro=round(dt / N, 2)), indent=1))
print(f"RENDER {N} cuadros en {dt:.0f} s ({dt / N:.2f} s/cuadro) -> {out}", flush=True)
