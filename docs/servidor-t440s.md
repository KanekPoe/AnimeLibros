# Almacén del proyecto en la T440s

Los archivos pesados (ilustraciones, capas, audio, renders, masters) viven en la T440s, en **`/mnt/contenido/animalibros/`** (el disco tiene 1.7 TB libres). El código y los documentos van en este repo. La conexión es por SSH; la dirección está en las notas locales de L14, no en el repo.

```
/mnt/contenido/animalibros/
├── README.md
├── libros/
│   └── _plantilla/            ← copiar para cada libro nuevo: cp -r _plantilla <slug>
│       ├── fuente/texto           texto original + nota de dominio público y fuente
│       ├── fuente/ilustraciones   escaneos de ilustraciones de dominio público
│       ├── arte/escaladas         Real-ESRGAN
│       ├── arte/capas             capas recortadas para parallax
│       ├── arte/generadas         imágenes generadas en Colab (solo si faltan)
│       ├── audio/{voz,musica,sfx}
│       ├── render/{borrador,final}  Fase A (local) / Fase B (aprobado)
│       ├── proxies                versiones ligeras para editar por Wi-Fi
│       ├── master                 master final
│       └── fichas                 fichas de plano: borrador → firma → sello
├── compartido/{musica,sfx,tipografias,luts}
├── herramientas/              scripts del proyecto
├── colab/{subir,descargas}    lotes sellados de ida y vuelta a Colab
├── publicar/                  paquetes listos para YouTube
└── logs/
```

Creado el 2026-12-18.
