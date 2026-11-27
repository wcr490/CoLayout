# Ubuntu and VirtualBox IC615

[简体中文](../zh/linux-ic615.md) | **English** · [Project home](../../README.en.md) · [Documentation](index.md)

The desktop and loopback Agent API run on Ubuntu. Virtuoso, OA libraries, the PDK and XStream run in a reachable IC615 VirtualBox guest. Configure a local SSH alias or forwarded port for that guest using the [setup guide](setup.md).

## Start the installation

Start the configured virtual machine, log into its desktop and launch Virtuoso in the intended guest project directory. Run these commands from the CoLayout checkout.

~~~bash
./tools/project.sh doctor
.venv/bin/python -m colayout_lite.bootstrap windows
.venv/bin/python -m colayout_lite.bootstrap connect
./tools/project.sh start
./tools/project.sh status
~~~

`./tools/project.sh` is equivalent to `./tools/project.sh start` and waits for the APP to become ready. Use the explicit `status` command to query a running APP.

On Wayland desktops with XWayland, the launcher defaults to Qt's `xcb` platform for popup-menu compatibility. Set `QT_QPA_PLATFORM` explicitly to select another backend.

If multiple CIWs are listed, pass `connect --window` with the ID that matches your guest project directory and log. Add `--bootstrap` for the first Bridge load in a fresh CIW. Check the reported process and project directory.

For paired import in IC615, open the matching schematic in Virtuoso and use Launch → Layout XL → Open Existing. Select the matching layout and save it before pulling into CoLayout. The importer uses native Layout XL bindings and its Check Against Source report. Routing targets come from the layout.

## Install and verify the client

Use `./setup.sh` to create a Python 3.13 environment via uv and install the pinned Bridge with its compatibility patches. Use `./tools/project.sh test` for the regression suite. For headless Qt tests, prefix that command with `QT_QPA_PLATFORM=xcb xvfb-run -a`.

The project binding lives in `.env` and `config/colayout_lite.json`. A legacy guest may require SSH compatibility settings scoped to its alias and a dedicated project key. Verify its host key. A user-local Python 3.6.15 interpreter on the guest can run the Bridge and remote DRC helpers.

With the APP running, `.venv/bin/python tools/create_layout_agent.py` creates the sibling `colayout-layout-agent` folder. Use `--update` for an existing folder. From that folder run the following checks.

~~~bash
./run-python service.py connect
./run-python api.py --client setup-probe workspace status
~~~

## SKY130A and Magic DRC

The integration has been verified with an existing IC615 SKY130A configuration and Magic 8.3.525. Configure the guest XStream executable and layer map, and the host Magic executable, PDK root, `sky130A.tech` and `sky130A.magicrc` through the process review workflow. Magic runs `drc(full)` on the verified private layout export. It checks the entire GDS, and CoLayout reports markers that intersect the selected area. This integration supports areas that require no input-geometry exclusions for child regions or native hierarchical modules.

Native validation covered a paired two-stage amplifier and five adjacent-layer single-cut vias from `li1` to `met5`. Via arrays require legal spacing parameters when the native definition supplies only single-cut spacing. The amplifier passed Magic DRC, and an intentional metal-width violation was detected and cleared after undo.

Open your paired layout in CoLayout, select the operation area and run Server DRC. The layout agent can run `server_drc_region` after claiming that area. Job artifacts in `artifacts/drc/jobs/` include the XStream log, Magic log, raw markers and result JSON. Keep process packages, layout archives and these artifacts local.

## IC615 with Calibre

Native validation also exercised wire and via creation and verified the desktop Write readback on a separate C13 amplifier test copy. XStream export and regional Calibre deck compilation were verified. Running Calibre DRC requires a valid license and the corresponding PDK rules.

---

[简体中文](../zh/linux-ic615.md) | **English** · [Project home](../../README.en.md) · [Documentation](index.md)
