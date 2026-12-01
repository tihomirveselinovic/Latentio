"""Start OpenSEM-Studio.  Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later

OpenSEM-Studio.exe --selftest report.txt   runs a check of the packaged program without
opening a window (used by the build script).
"""
import sys


def selftest(report_path):
    import os
    import traceback
    lines = []
    code = 1
    try:
        import numpy
        import pandas
        import PySide6
        lines.append(f"numpy {numpy.__version__}, pandas {pandas.__version__}, PySide6 {PySide6.__version__}")
        from opensem.engine import find_rscript, run_input
        from opensem.output_mplus import format_output
        lines.append(f"R: {find_rscript()}")
        base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        ex = os.path.join(base, "examples")
        for name, chisq in (("ex1_cfa.inp", 85.306), ("ex3_cfa_categorical.inp", None)):
            job, res = run_input(open(os.path.join(ex, name)).read(), ex)
            format_output(job, res)
            if not res.get("converged"):
                raise RuntimeError(f"{name}: model did not converge: {res.get('error')}")
            if chisq is not None and abs(res["fit"]["chisq"] - chisq) > 0.01:
                raise RuntimeError(f"{name}: wrong chi-square {res['fit']['chisq']}")
            lines.append(f"{name}: OK")
        # mediation with a short parallel bootstrap (checks MODEL INDIRECT, DEFINE and R workers)
        from opensem.engine import run_job
        from opensem.mplus_parser import parse_input
        for name in ("ex5_mediation.inp", "ex6_moderated_mediation.inp"):
            job = parse_input(open(os.path.join(ex, name)).read().replace("5000", "40"))
            res = run_job(job, ex, cores=2)
            format_output(job, res)
            if not res.get("converged") or not res.get("boot") or res["boot"]["completed"] < 35:
                raise RuntimeError(f"{name}: bootstrap failed: {res.get('error')} {res.get('warnings')}")
            lines.append(f"{name}: OK (bootstrap on {res['boot']['cores']} cores)")
        import openpyxl, pyreadstat  # noqa: F401  (Excel and SPSS readers)
        lines.append("SELFTEST PASSED")
        code = 0
    except Exception:
        lines.append("SELFTEST FAILED")
        lines.append(traceback.format_exc())
    with open(report_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return code


def selftest_gui(report_path):
    """Opens the real main window off-screen, presses Run and checks that the output appears."""
    import os
    import time
    import traceback
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    lines, code = [], 1
    try:
        from PySide6.QtCore import QEventLoop, QSettings, QTimer
        from PySide6.QtWidgets import QApplication
        from opensem.gui.main_window import MainWindow
        app = QApplication(sys.argv[:1])
        test_settings = QSettings("OpenSEM-Studio", "OpenSEM-Studio-selftest")  # never touch the user's settings
        test_settings.clear()
        w = MainWindow(settings=test_settings)
        w.show()
        base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        w.open_input(os.path.join(base, "examples", "ex1_cfa.inp"))
        w.run()
        loop, t0 = QEventLoop(), time.time()
        timer = QTimer()
        timer.timeout.connect(lambda: (w.thread is None or time.time() - t0 > 180) and loop.quit())
        timer.start(200)
        loop.exec()
        for _ in range(20):
            app.processEvents()
            time.sleep(0.05)
        tabs = [w.tabs.tabText(i) for i in range(w.tabs.count())]
        text = w.tabs.widget(w.tabs.count() - 1).toPlainText() if len(tabs) > 1 else ""
        lines.append(f"tabs: {tabs}; status: {w.statusBar().currentMessage()}; Run enabled: {w.run_btn.isEnabled()}")
        if w.thread is not None:
            raise RuntimeError("the analysis did not finish within 3 minutes")
        if not w.run_btn.isEnabled() or "THE MODEL ESTIMATION TERMINATED NORMALLY" not in text:
            raise RuntimeError("the output did not appear in the window:\n" + text[-1500:])
        lines.append("GUI SELFTEST PASSED")
        code = 0
    except Exception:
        lines.append("GUI SELFTEST FAILED")
        lines.append(traceback.format_exc())
    with open(report_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return code


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--selftest":
        sys.exit(selftest(sys.argv[2]))
    if len(sys.argv) >= 3 and sys.argv[1] == "--selftest-gui":
        sys.exit(selftest_gui(sys.argv[2]))
    from opensem.gui.main_window import main
    main()
