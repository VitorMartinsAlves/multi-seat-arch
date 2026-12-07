#!/usr/bin/env python3
"""Bound lease transport waits and handle disconnects on the pinned DLM."""
from pathlib import Path
import sys


def replace(path, old, new):
    text = path.read_text()
    if new in text:
        return
    if text.count(old) != 1:
        raise RuntimeError(f"Unexpected DLM transport source: {path}")
    path.write_text(text.replace(old, new, 1))


def patch_tree(root):
    client = root / "libdlmclient/dlmclient.c"
    replace(client, "#include <sys/socket.h>", "#include <sys/socket.h>\n#include <sys/time.h>")
    replace(client, "\twhile (connect(dlm_server_sock, (struct sockaddr *)&sa,",
            """	/* MSA: prevent one stalled manager from blocking a login forever.
	 * The control socket intentionally survives the Atrium exec. */
	struct timeval timeout = { .tv_sec = 1, .tv_usec = 0 };
	if (setsockopt(dlm_server_sock, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout)) < 0 ||
	    setsockopt(dlm_server_sock, SOL_SOCKET, SO_SNDTIMEO, &timeout, sizeof(timeout)) < 0) {
		int saved = errno;
		close(dlm_server_sock);
		errno = saved;
		return false;
	}
	while (connect(dlm_server_sock, (struct sockaddr *)&sa,""")
    protocol = root / "common/dlm-protocol.c"
    replace(protocol, "while (sendmsg(socket, &msg, 0) < 1)",
            "while (sendmsg(socket, &msg, MSG_NOSIGNAL) < 1)")
    replace(protocol, "if (sendmsg(socket, &msg, 0) < 0)",
            "if (sendmsg(socket, &msg, MSG_NOSIGNAL) < 0)")
    replace(protocol, "while ((len = recvmsg(socket, &msg, 0)) <= 0)",
            "while ((len = recvmsg(socket, &msg, MSG_CMSG_CLOEXEC)) <= 0)")
    server = root / "drm-lease-manager/lease-server.c"
    replace(server, "if (listen(server_socket, 0))", "if (listen(server_socket, 8))")
    replace(server, """		if (ev.events & POLLIN)
			request = parse_client_request(sock);

		if (request < 0 && (ev.events & POLLHUP))
			request = LS_REQ_CLIENT_DISCONNECT;""",
            """		if (ev.events & POLLIN) {
			request = parse_client_request(sock);
			/* Invalid messages or EOF must free a client slot. */
			if (request < 0)
				request = LS_REQ_CLIENT_DISCONNECT;
		}

		if (request < 0 && (ev.events & (POLLHUP | POLLERR)))
			request = LS_REQ_CLIENT_DISCONNECT;""")
    main = root / "drm-lease-manager/main.c"
    replace(main, '"-k, --keep-on-crash \\tDon\'t close lease on client crash\\n",\n'
                  '\t    "-u, --enable-universal-plane',
            '"-k, --keep-on-crash \\tDon\'t close lease on client crash\\n"\n'
            '\t    "-u, --enable-universal-plane')
    replace(main, 'const char *opts = "vtkhcu:";', 'const char *opts = "vtkhc:u:";')


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-dlm-transport.py SOURCE")
    patch_tree(Path(sys.argv[1]))
