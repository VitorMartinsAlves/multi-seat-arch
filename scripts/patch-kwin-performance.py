#!/usr/bin/env python3
"""Opt-in normal GPU priority experiment and private frame trace output."""
from pathlib import Path
import sys

MARKER = "MULTI_SEAT_ARCH_PERFORMANCE_PROFILE"


def patch_tree(root: Path) -> None:
    egl = root / "src/opengl/eglcontext.cpp"
    text = egl.read_text()
    if MARKER not in text:
        anchor = '    const bool haveContextPriority = display->hasExtension(QByteArrayLiteral("EGL_IMG_context_priority"));'
        if text.count(anchor) != 1:
            raise RuntimeError("KWin EGL priority anchor changed")
        text = text.replace(anchor,
            '    // MULTI_SEAT_ARCH_PERFORMANCE_PROFILE: diagnostic only.\\n'
            '    const bool haveContextPriority = qEnvironmentVariableIntValue("MSA_KWIN_NORMAL_PRIORITY") == 0\\n'
            '        && display->hasExtension(QByteArrayLiteral("EGL_IMG_context_priority"));', 1)
        egl.write_text(text)
    loop = root / "src/core/renderloop.cpp"
    text = loop.read_text()
    if MARKER not in text:
        anchor = '        m_debugOutput = std::fstream(qPrintable("kwin perf statistics " + output->name() + ".csv"), std::ios::out);'
        if text.count(anchor) != 1:
            raise RuntimeError("KWin render trace anchor changed")
        text = text.replace(anchor,
            '        // MULTI_SEAT_ARCH_PERFORMANCE_PROFILE: per-login trace destination.\\n'
            '        const QString traceDir = QString::fromLocal8Bit(qgetenv("MSA_KWIN_TRACE_DIR"));\\n'
            '        const QString tracePrefix = traceDir.isEmpty() ? QString() : traceDir + QLatin1Char(\'/\');\\n'
            '        m_debugOutput = std::fstream(qPrintable(tracePrefix + "kwin perf statistics " + output->name() + ".csv"), std::ios::out);', 1)
        loop.write_text(text)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-kwin-performance.py SOURCE")
    patch_tree(Path(sys.argv[1]))
