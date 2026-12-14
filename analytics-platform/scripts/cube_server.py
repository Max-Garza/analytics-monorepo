"""Start, query and stop the local Cube server."""

import json
import os
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

DEFAULT_PORT = 4000
MINIMUM_NODE = 20
START_SECONDS = 90
QUERY_SECONDS = 120
SERVER = "node_modules/@cubejs-backend/server/bin/server"


class CubeError(RuntimeError):
    """Raised when Cube cannot run or cannot answer."""


def node_version(node: str) -> str:
    """Return what ``node --version`` prints."""
    return subprocess.run(
        [node, "--version"], capture_output=True, encoding="utf-8", check=True
    ).stdout.strip()


def server_command(
    folder: Path,
    which: Callable[[str], str | None] = shutil.which,
    version: Callable[[str], str] = node_version,
) -> tuple[str, ...]:
    """Build the command that starts Cube, after checking it can run.

    Args:
        folder: The semantic modeling folder, which the command must run in.
        which: Finds a program on the path.
        version: Reports a Node.js executable's version.

    Returns:
        The command.

    Raises:
        CubeError: If Node.js or the packages are missing, saying how to install them.
    """
    install = f"install Node.js {MINIMUM_NODE} or later, then run 'npm ci' in {folder}"
    node = which("node")
    if node is None:
        raise CubeError(f"Node.js was not found: {install}")
    found = version(node)
    if int(found.lstrip("v").split(".")[0]) < MINIMUM_NODE:
        raise CubeError(f"Node.js {found} is too old: {install}")
    if not (folder / SERVER).is_file():
        raise CubeError(f"Cube is not installed: run 'npm ci' in {folder}")
    return (node, "-r", "./localhost.js", SERVER)


def environment(published: Path, port: int) -> dict[str, str]:
    """Build the environment Cube runs in; ``cube.js`` sets the rest."""
    return {
        **os.environ,
        "NODE_ENV": "production",
        "CUBEJS_TELEMETRY": "false",
        "PORT": str(port),
        "ANALYTICS_PUBLISHED": str(published),
    }


def free_port() -> int:
    """Return a port that nothing is listening on."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def is_listening(port: int) -> bool:
    """Say whether something accepts connections on a local port."""
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex(("127.0.0.1", port)) == 0


@contextmanager
def running(folder: Path, published: Path, port: int, log: Path) -> Iterator[str]:
    """Run Cube for the length of a block and always stop it afterwards.

    Args:
        folder: The semantic modeling folder.
        published: Folder of mart files to serve.
        port: Local port to listen on.
        log: File that receives Cube's output.

    Yields:
        The server's base URL.

    Raises:
        CubeError: If the port is taken or Cube does not become ready.
    """
    command = server_command(folder)
    if is_listening(port):
        raise CubeError(f"port {port} is already in use")
    url = f"http://127.0.0.1:{port}"
    with log.open("w", encoding="utf-8") as output:
        process = subprocess.Popen(
            command,
            cwd=folder,
            env=environment(published, port),
            stdout=output,
            stderr=subprocess.STDOUT,
        )
        try:
            _wait_until_ready(url, process, log)
            yield url
        finally:
            process.terminate()
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def _wait_until_ready(url: str, process: subprocess.Popen, log: Path) -> None:
    deadline = time.monotonic() + START_SECONDS
    while time.monotonic() < deadline and process.poll() is None:
        try:
            with urllib.request.urlopen(f"{url}/readyz", timeout=5):
                return
        except OSError:
            time.sleep(0.5)
    tail = "\n".join(log.read_text(encoding="utf-8", errors="replace").splitlines()[-20:])
    raise CubeError(f"Cube did not start:\n{tail}")


def request(url: str, path: str, parameters: Mapping[str, str] | None = None) -> dict:
    """Call Cube's REST interface, waiting while it is still working on the answer.

    Args:
        url: The server's base URL.
        path: Path under ``/cubejs-api/v1/``.
        parameters: Query string values.

    Returns:
        The decoded reply.

    Raises:
        CubeError: With Cube's own message if it cannot answer.
    """
    address = f"{url}/cubejs-api/v1/{path}"
    if parameters:
        address += f"?{urllib.parse.urlencode(parameters)}"
    deadline = time.monotonic() + QUERY_SECONDS
    while True:
        try:
            with urllib.request.urlopen(address, timeout=QUERY_SECONDS) as reply:
                body = json.load(reply)
        except urllib.error.HTTPError as error:
            raise CubeError(error.read().decode("utf-8", errors="replace")) from error
        except OSError as error:
            raise CubeError(f"cannot reach Cube at {url}: {error}") from error
        if body.get("error") != "Continue wait":
            if "error" in body:
                raise CubeError(str(body["error"]))
            return body
        if time.monotonic() > deadline:
            raise CubeError("the query did not finish in time")


def load(url: str, query: Mapping) -> list[dict]:
    """Run one query and return its rows."""
    return request(url, "load", {"query": json.dumps(query)})["data"]


def meta(url: str) -> list[dict]:
    """Return every cube and view Cube serves, with its members."""
    return request(url, "meta")["cubes"]
