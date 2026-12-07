"""Entrada de `afm.exe` (consola). Además de la línea de comandos tiene `afm diagnostico [archivo]`."""
import sys

if __name__ == "__main__":
    if sys.argv[1:2] == ["sonda-gl"]:                      # la usa `arranque.py` para decidir el modo compatible
        import moderngl

        if moderngl.create_standalone_context(require=330).version_code < 330:
            sys.exit(3)
        # lo que decide si el visor anda es el contexto que crea GTK (GDK), no el de moderngl: hay placas donde moderngl
        # llega a 3.3 y GDK no puede crear el suyo («Intentando usar EGL pero está desactivado»)
        import gi

        gi.require_version("Gtk", "4.0")
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk, GLib, Gtk

        if not Gtk.init_check():
            sys.exit(4)
        try:
            ctx = Gdk.Display.get_default().create_gl_context()
            ctx.set_allowed_apis(Gdk.GLAPI.GL)
            ctx.set_required_version(3, 3)
            ctx.realize()
        except GLib.Error as e:
            print(f"GDK no puede crear un contexto OpenGL 3.3: {e.message}", file=sys.stderr)
            sys.exit(5)
        sys.exit(0)
    if sys.argv[1:2] == ["diagnostico"]:
        from diagnostico import main

        sys.exit(main(sys.argv[2:]))
    from afm.cli import main

    sys.exit(main())
