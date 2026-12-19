"""Línea de comandos del compositor de títeres.

  python -m titeres render <escena.json> -o <clip.mp4> [--region lamina|recuadro] [--sin-audio]
                           [--motor titeres|blender]
  python -m titeres cuadros <escena.json> [--salida DIR] [--motor titeres|blender]
  python -m titeres todas <libro> [lámina ...] [--procesos N] [--motor titeres|blender]

`cuadros` escribe render/fNNNNN.png + meta.json (lo que lee animar.py). `todas` hace lo mismo
con todas las escenas de un libro, una lámina por proceso, y deja muestras, hoja de contacto
y reporte.json. Blender queda de respaldo con --motor blender.
"""
import argparse
import sys

from . import motor


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m titeres", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="orden", required=True)
    r = sub.add_parser("render", help="clip mp4 de una escena")
    r.add_argument("escena"); r.add_argument("-o", "--salida", required=True)
    r.add_argument("--region", choices=["lamina", "recuadro"], default="lamina")
    r.add_argument("--sin-audio", action="store_true")
    r.add_argument("--motor", choices=["titeres", "blender"], default="titeres")
    c = sub.add_parser("cuadros", help="cuadros PNG del recuadro + meta.json para animar.py")
    c.add_argument("escena"); c.add_argument("--salida")
    c.add_argument("--motor", choices=["titeres", "blender"], default="titeres")
    t = sub.add_parser("todas", help="todas las escenas de un libro, en paralelo")
    t.add_argument("libro"); t.add_argument("laminas", nargs="*")
    t.add_argument("--procesos", type=int, default=0)
    t.add_argument("--motor", choices=["titeres", "blender"], default="titeres")
    t.add_argument("--forzar", action="store_true", help="renderizar aunque el render esté al día")
    a = ap.parse_args(argv)
    if a.orden == "render":
        info = motor.clip(a.escena, a.salida, region=a.region, audio=not a.sin_audio, motor=a.motor)
    elif a.orden == "cuadros":
        info = motor.cuadros(a.escena, a.salida, motor=a.motor)
    else:
        info = motor.todas(a.libro, a.laminas, procesos=a.procesos, motor=a.motor, forzar=a.forzar)
        return 1 if any(x["estado"] == "error" for x in info["laminas"]) else 0
    print(info)
    return 0


if __name__ == "__main__":
    sys.exit(main())
