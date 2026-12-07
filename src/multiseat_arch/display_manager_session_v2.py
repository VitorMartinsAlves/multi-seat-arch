from __future__ import annotations

import os
import signal
import stat
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import display_manager_session as base
from .gpu_access import configure_kwin_gpu

def _start_kwin(*, greeter: bool) -> tuple[subprocess.Popen, dict[str, str]]:
    if not Path(base.KWIN).is_file():
        raise RuntimeError("KWin experimental ausente; rode scripts/build-kwin-plasma.sh.")

    connector = base._connector_from_seat()
    lease_fd = base._lease_fd()
    card = connector.split("-", 1)[0]
    # Greeters share a uid and need private runtime sockets. Authenticated
    # users have unique uids: use the normal user runtime so KWin wrapper,
    # D-Bus activation and Steam all agree about relative Wayland sockets.
    runtime = base._runtime_dir() if greeter else Path(f"/run/user/{os.getuid()}")
    if not runtime.is_dir():
        raise RuntimeError(f"Runtime directory unavailable: {runtime}")
    lease_stat = os.fstat(lease_fd)
    card_stat = Path(f"/dev/dri/{card}").stat()
    if not stat.S_ISCHR(lease_stat.st_mode) or lease_stat.st_rdev != card_stat.st_rdev:
        raise RuntimeError(f"DRM lease fd does not match {card}")
    before = base._snapshot(runtime)

    env = os.environ.copy()
    env.pop("WAYLAND_DISPLAY", None)
    env.pop("DISPLAY", None)
    env.pop("XAUTHORITY", None)
    env.pop("WAYLAND_SOCKET", None)
    env.pop("KWIN_WAYLAND_NO_XAUTHORITY", None)
    # Atrium already handed us a live DRM lease fd. Do not propagate the
    # textual lease name into KWin as well: keeping both mechanisms enabled can
    # make KWin try to reacquire the same lease later. The actual inherited
    # fd is the single source of truth; never overwrite a fixed descriptor.
    env.pop("KWIN_DRM_LEASE", None)
    env.update(
        {
            "KWIN_DRM_LEASE_FD": str(lease_fd),
            "KWIN_DRM_DEVICES": f"/dev/dri/{card}",
            "MSA_GPU_CARD": card,
            "XDG_RUNTIME_DIR": str(runtime),
            "XDG_SESSION_TYPE": "wayland",
            "QT_QPA_PLATFORM": "wayland",
            "MOZ_ENABLE_WAYLAND": "1",
        }
    )
    configure_kwin_gpu(env, card, required=not greeter)
    from .presentation_profile import apply_profile

    apply_profile(env, card, greeter=greeter)
    print(f"MSA GPU: {connector} presentation profile={env['MSA_GPU_PROFILE']}", file=sys.stderr)
    if greeter:
        env["MSA_KWIN_GREETER"] = "1"
    else:
        env.pop("MSA_KWIN_GREETER", None)
    if not greeter:
        env["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={runtime}/bus"
    if greeter:
        env["XDG_CURRENT_DESKTOP"] = "KDE"
        env["XDG_SESSION_DESKTOP"] = "KDE"

    args = [base.KWIN]
    if greeter:
        args.extend(["--no-lockscreen", "--no-global-shortcuts"])

    os.set_inheritable(lease_fd, False)
    proc = subprocess.Popen(
        args, env=env, pass_fds=(lease_fd,), start_new_session=True,
    )

    try:
        display = _wait_wrapper_socket(runtime, before, proc)
    except BaseException:
        _terminate_group(proc)
        raise
    client_env = env.copy()
    for key in ("KWIN_DRM_LEASE_FD", "KWIN_DRM_LEASE", "KWIN_DRM_DEVICES", "KWIN_RENDER_NODES",
                "KWIN_DRM_NO_DIRECT_SCANOUT", "MSA_KWIN_NORMAL_PRIORITY", "KWIN_LOG_PERFORMANCE_DATA"):
        client_env.pop(key, None)
    client_env["WAYLAND_DISPLAY"] = display
    # The wrapper binds its socket before KWin has a live Wayland server.
    # A real protocol round trip distinguishes readiness from a listening fd.
    probe = shutil.which("wayland-info")
    if probe:
        try:
            result = subprocess.run([probe], env=client_env, text=True,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    timeout=15, check=False)
            if result.returncode:
                raise RuntimeError(f"KWin Wayland probe failed: {result.stderr.strip()}")
            _verify_output(result.stdout, connector.split("-", 1)[1])
        except BaseException:
            _terminate_group(proc)
            raise
    return proc, client_env


def _terminate_group(proc: subprocess.Popen | None) -> None:
    """Terminate wrapper and its descendants even if the wrapper already died."""
    if proc is None:
        return
    # start_new_session makes the child's PID its private process group.
    # Do not send signals to our own session or other seats.
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline:
        proc.poll()  # reap the leader so an empty process group disappears
        try:
            os.killpg(proc.pid, 0)
        except ProcessLookupError:
            break
        time.sleep(0.05)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=3)


def _exit_on_signal(signum, _frame):
    # Ensure Atrium's SIGTERM takes the normal finally/cleanup path.
    # Ignore repeated termination signals while tearing down the children.
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    raise SystemExit(128 + signum)


def _install_signal_handlers():
    signal.signal(signal.SIGTERM, _exit_on_signal)
    signal.signal(signal.SIGINT, _exit_on_signal)


def _proc_parent_map() -> dict[int, int]:
    parents: dict[int, int] = {}
    try:
        entries = list(Path("/proc").iterdir())
    except OSError:
        return parents
    for entry in entries:
        if not entry.name.isdigit():
            continue
        try:
            for line in (entry / "status").read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.startswith("PPid:"):
                    parents[int(entry.name)] = int(line.split()[1])
                    break
        except (OSError, ValueError, IndexError):
            continue
    return parents


def _is_descendant(pid: int, ancestor: int, parents: dict[int, int]) -> bool:
    seen: set[int] = set()
    current = pid
    while current > 1 and current not in seen:
        if current == ancestor:
            return True
        seen.add(current)
        current = parents.get(current, 0)
    return False


def _value_after(argv: list[str], option: str) -> str:
    try:
        index = argv.index(option)
    except ValueError:
        return ""
    if index + 1 >= len(argv):
        return ""
    return argv[index + 1]


def _kwin_child(wrapper_pid: int) -> tuple[int, list[str]] | None:
    parents = _proc_parent_map()
    for pid in sorted(parents):
        if pid == wrapper_pid or not _is_descendant(pid, wrapper_pid, parents):
            continue
        try:
            raw = (Path("/proc") / str(pid) / "cmdline").read_bytes()
        except OSError:
            continue
        argv = [part.decode(errors="ignore") for part in raw.split(b"\0") if part]
        if argv and Path(argv[0]).name == "kwin_wayland":
            return pid, argv
    return None


def _kwin_child_args(wrapper_pid: int) -> list[str]:
    child = _kwin_child(wrapper_pid)
    return child[1] if child else []


def _wait_wrapper_socket(runtime: Path, before: dict, proc: subprocess.Popen,
                         timeout: float = 25.0) -> str:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"KWin wrapper exited: {proc.returncode}")
        display = _value_after(_kwin_child_args(proc.pid), "--socket")
        if display and Path(display).name == display and display.startswith("wayland-"):
            path = runtime / display
            fp = base._socket_fingerprint(path)
            if fp is not None and before.get(display) != fp and base._connectable(path):
                return display
        time.sleep(0.1)
    raise RuntimeError("KWin did not publish its own Wayland socket")


def _verify_output(output: str, expected: str) -> None:
    # wayland-info prints wl_output names on recent Wayland versions.
    # Fail when names are available and the seat is attached to another
    # output; older versions without names still pass protocol readiness.
    import re
    names = []
    outputs = 0
    in_output = False
    for line in output.splitlines():
        if line.startswith("interface:"):
            in_output = bool(re.match(r"interface: ['\"]wl_output['\"]", line))
            outputs += int(in_output)
        elif in_output:
            match = re.match(r"\s*name:\s*(.+)$", line)
            if match:
                names.append(match.group(1).strip().strip("'\""))
    if not outputs:
        raise RuntimeError(f"KWin has no physical output for {expected}")
    if names and set(names) != {expected}:
        raise RuntimeError(f"KWin output mismatch: expected {expected}, got {names}")


def _x11_env_from_kwin_wrapper(wrapper_pid: int, timeout: float = 2.0) -> dict[str, str]:
    """Recover this seat's DISPLAY/XAUTHORITY from wrapper-launched KWin.

    kwin_wayland_wrapper allocates the X11 display socket and Xauthority file
    before starting kwin_wayland, then passes both as command-line arguments.
    Reading those arguments is seat-local and does not depend on XWayland being
    spawned yet (Plasma 6 may start XWayland lazily on first X11 client).
    """
    deadline = time.monotonic() + max(timeout, 0.0)
    while True:
        argv = _kwin_child_args(wrapper_pid)
        display = _value_after(argv, "--xwayland-display")
        authority = _value_after(argv, "--xwayland-xauthority")
        if display and authority:
            return {"DISPLAY": display, "XAUTHORITY": authority}
        if time.monotonic() >= deadline:
            return {}
        time.sleep(0.05)


def _restore_user_runtime(env: dict[str, str]) -> None:
    isolated_runtime = Path(env.get("XDG_RUNTIME_DIR", ""))
    display = env.get("WAYLAND_DISPLAY", "")
    user_runtime = Path(f"/run/user/{os.getuid()}")
    if display and not os.path.isabs(display) and isolated_runtime != user_runtime:
        env["WAYLAND_DISPLAY"] = str(isolated_runtime / display)
    env["XDG_RUNTIME_DIR"] = str(user_runtime)
    env.pop("PULSE_SERVER", None)


def greeter_main() -> int:
    """Run the distribution's real KDE/SDDM greeter on this leased display.

    Atrium remains the PAM/session backend because it understands our synthetic
    connector seats and hands KWin the DRM lease. The SDDM greeter is only the
    user-facing login UI; sddm_greeter_bridge translates its login request back
    into Atrium's credential/result pipes.
    """
    _install_signal_handlers()
    kwin: subprocess.Popen | None = None
    try:
        kwin, env = _start_kwin(greeter=True)
        from .sddm_greeter_bridge import run_sddm_greeter

        return run_sddm_greeter(env)
    except Exception as exc:
        print(f"multi-seat-arch KDE login greeter: {exc}", file=sys.stderr)
        return 1
    finally:
        _terminate_group(kwin)


def plasma_main() -> int:
    _install_signal_handlers()
    kwin: subprocess.Popen | None = None
    session: subprocess.Popen | None = None
    try:
        kwin, env = _start_kwin(greeter=False)
        from .graphics_health import process_identity, require_same_process, verify_renderer

        child = _kwin_child(kwin.pid)
        identity = process_identity(child[0]) if child else None
        if identity is None:
            raise RuntimeError("KWin real process not found after Wayland readiness")
        evidence = verify_renderer(identity[0], env)
        require_same_process(identity)
        if evidence["hardware"] is False:
            raise RuntimeError(f"MSA GPU: {evidence['reason']}: {evidence.get('renderer')}; refusing degraded login")
        print(f"MSA GPU: compositor renderer={evidence}", file=sys.stderr)
        helper = shutil.which("multi-seat-arch-plasma-session")
        if not helper:
            raise RuntimeError("multi-seat-arch-plasma-session não encontrado.")
        env.update(
            {
                "XDG_CURRENT_DESKTOP": "KDE",
                "XDG_SESSION_DESKTOP": "KDE",
                "KDE_FULL_SESSION": "true",
                "KDE_SESSION_VERSION": "6",
            }
        )
        env.pop("KWIN_DRM_LEASE_FD", None)
        env.pop("KWIN_DRM_LEASE", None)
        env.pop("KWIN_DRM_DEVICES", None)

        # The launcher uses kwin_wayland_wrapper. It allocates DISPLAY and
        # XAUTHORITY before XWayland itself starts, so this works with lazy
        # XWayland without adding an artificial startup delay.
        env.update(_x11_env_from_kwin_wrapper(kwin.pid, timeout=2.0))

        _restore_user_runtime(env)
        env["MSA_WAYLAND_DISPLAY"] = env["WAYLAND_DISPLAY"]
        session = subprocess.Popen([helper], env=env, start_new_session=True)
        while True:
            code = session.poll()
            if code is not None:
                return code
            if kwin.poll() is not None:
                raise RuntimeError("KWin encerrou antes da sessão Plasma.")
            # The wrapper can remain alive and restart its child; old games
            # cannot reconnect to a replacement Wayland compositor.
            require_same_process(identity)
            time.sleep(0.5)
    except Exception as exc:
        print(f"multi-seat-arch Plasma login session: {exc}", file=sys.stderr)
        return 1
    finally:
        _terminate_group(session)
        _terminate_group(kwin)
