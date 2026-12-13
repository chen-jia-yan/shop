# 后台启动本工具的一个命令：不开终端窗口，不占用当前终端，输出写到日志文件。
# 审核服务（serve）和后台对比（_job）都用它。
import sys, pathlib, subprocess

MAIN = str(pathlib.Path(__file__).resolve().parent)       # pdfcmp 文件夹，python 可以直接运行它

DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_NO_WINDOW = 0x08000000


def spawn(args, logfile):
    """python <pdfcmp> <args...>，在后台运行。
    Windows：优先用 pythonw.exe（没有控制台窗口），它再开的并行子进程也是 pythonw，同样没有窗口；
    找不到 pythonw 时用 python.exe + 隐藏的控制台（CREATE_NO_WINDOW），子进程继承这个隐藏的控制台，也不会弹窗口。"""
    logfile = pathlib.Path(logfile)
    logfile.parent.mkdir(parents=True, exist_ok=True)
    lf = open(logfile, "a", encoding="utf-8")
    try:
        if sys.platform.startswith("win"):
            exe = pathlib.Path(sys.executable)
            pw = exe.with_name("pythonw.exe")
            if pw.exists():
                cmd, flags = [str(pw), MAIN] + list(args), DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
            else:
                cmd, flags = [str(exe), MAIN] + list(args), CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
            subprocess.Popen(cmd, creationflags=flags, stdin=subprocess.DEVNULL, stdout=lf, stderr=lf, close_fds=True)
        else:
            subprocess.Popen([sys.executable, MAIN] + list(args), start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=lf, stderr=lf, close_fds=True)
    finally:
        lf.close()


def quiet_stdio(logfile):
    """后台进程（pythonw）可能没有输出通道：把输出接到日志文件，print 不会出错。"""
    if sys.stdout is None or sys.stderr is None:
        logfile = pathlib.Path(logfile)
        logfile.parent.mkdir(parents=True, exist_ok=True)
        f = open(logfile, "a", encoding="utf-8")
        sys.stdout = sys.stdout or f
        sys.stderr = sys.stderr or f
