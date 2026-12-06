"""Entrada de `afm.exe` (consola). Además de la línea de comandos tiene `afm diagnostico [archivo]`."""
import sys

if __name__ == "__main__":
    if sys.argv[1:2] == ["sonda-gl"]:                      # la usa `arranque.py` para decidir el modo compatible
        import moderngl

        sys.exit(0 if moderngl.create_standalone_context(require=330).version_code >= 330 else 3)
    if sys.argv[1:2] == ["diagnostico"]:
        from diagnostico import main

        sys.exit(main(sys.argv[2:]))
    from afm.cli import main

    sys.exit(main())
