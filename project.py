import sys

from maltego_trx.handler import handle_run
from maltego_trx.maltego import MaltegoTransform
from maltego_trx.registry import register_transform_classes
from maltego_trx.server import app as application

import transforms

register_transform_classes(transforms)


def main(argv):
    # Maltego reads stdout as XML. ASCII with numeric character references is valid XML whatever
    # code page the computer uses, so a name such as "Lodz" with accents cannot crash the print.
    sys.stdout.reconfigure(encoding="ascii", errors="xmlcharrefreplace")
    # An empty properties argument would crash maltego-trx before any code of ours runs.
    if len(argv) > 4 and argv[1].lower() == "local" and argv[4] == "":
        argv = argv[:4]
    try:
        handle_run("__main__", argv, application)
    except Exception:
        # Never show the exception text: it could hold request details.
        response = MaltegoTransform()
        response.addUIMessage("The transform could not read its input.", messageType="PartialError")
        print(response.returnOutput())


if __name__ == "__main__":
    main(sys.argv)
