import os, sys
from pathlib import Path
if sys.stdout is None:
    sys.stdout = open(os.devnull, 'w')
if sys.stderr is None:
    sys.stderr = open(os.devnull, 'w')
os.environ.setdefault('HF_HUB_DISABLE_PROGRESS_BARS','1')
import course
course.ctypes.windll.user32.SetProcessDPIAware()
root = course.tk.Tk()
app = course.App(root)
if len(sys.argv)==3 and sys.argv[1]=='--check-file':
    source=Path(sys.argv[2]).resolve(strict=True)
    if not source.is_file():
        raise ValueError('Expected a file')
    app.base=source.parent/'transcriber-check'
    app.destination.set(str(app.base))
    app.lang.set('纯英文')
    root.withdraw()
    app.start(source)
    def finish():
        if app.active:
            root.after(200,finish)
        else:
            root.destroy()
    root.after(200,finish)
root.mainloop()
