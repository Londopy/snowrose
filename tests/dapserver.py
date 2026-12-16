"""A stand-in for an OPeNDAP server, for tests: files are dicts of name to (type, array, attributes)."""

import re

import numpy as np

SENT_AS = {"Int16": ">i4", "Int32": ">i4", "Float32": ">f4", "Float64": ">f8"}


class Server:
    def __init__(self, files, change=lambda body: body):
        self.files = files
        self.change = change  # what goes wrong on the way
        self.asked = []

    def get(self, url):
        self.asked.append(url)
        path, _, query = url.partition("?")
        base, _, kind = path.rpartition(".")
        held = self.files[base]
        if kind == "das":
            blocks = [f"    {n} {{\n" + "".join(f"        Float64 {k} {v};\n" for k, v in a.items()) + "    }\n" for n, (_, _, a) in held.items()]
            return ("Attributes {\n" + "".join(blocks) + "}\n").encode()
        head, data = "Dataset {\n", b""
        for part in query.split(","):
            name = re.match(r"\w+", part).group(0)
            spans = [slice(int(a), int(b) + 1) for a, b in re.findall(r"%5B(\d+):1:(\d+)%5D", part)]
            sort, values, _ = held[name]
            values = np.asarray(values)[tuple(spans)]
            head += f"    {sort} {name}" + "".join(f"[d{k} = {n}]" for k, n in enumerate(values.shape)) + ";\n"
            data += np.array([values.size] * 2, ">u4").tobytes() + values.astype(SENT_AS[sort]).tobytes()
        return self.change(head.encode() + b"} file;\n\nData:\n" + data)
