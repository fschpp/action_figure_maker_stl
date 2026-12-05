"""Entrada de `afm.exe` (consola). Además de la línea de comandos tiene `afm diagnostico [archivo]`."""
import sys

if __name__ == "__main__":
    if sys.argv[1:2] == ["diagnostico"]:
        from diagnostico import main

        sys.exit(main(sys.argv[2:]))
    from afm.cli import main

    sys.exit(main())
