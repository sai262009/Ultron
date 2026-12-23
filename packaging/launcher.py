import sys

if "--overlay" in sys.argv:
    from ultron.ui import pill
    pill.serve()
else:
    from ultron.cli import main
    main()
