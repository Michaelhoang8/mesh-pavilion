# Mesh Pavilion

Three things to do with a 3D model before you make it: work out how to print it, cut it open, and check the finished part will fit.

![A 3D printer laying down plastic line by line until a test part is finished](docs/images/print.webp)

## One long line

That's all a 3D printer draws. This turns a model into the line, layer by layer, and tells you how long it'll take and how much plastic it needs. The part above is 466 metres of line.

**Try it:** download [`print/index.html`](print/index.html) and open it. Nothing to install.

- **Open your own model.** Any `.stl` file. It stays on your computer.
- **Change your mind.** Thinner layers, more filling, thicker walls, and see what each one costs you in time.
- **Drag through the print.** Every line in the order the printer draws it, or one layer from above.
- **Save the file the printer reads.** It's ordinary G-code.

![One layer from above, with walls, filling and holes, and where the time goes](docs/images/inside.webp)

PrusaSlicer, which lots of people print with, was given the same part and settings:

| Layers | Filled | Our time | Theirs | Our plastic | Theirs |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.1 mm | 20% | 278 min | 262 min | 39.9 g | 43.2 g |
| 0.2 mm | 20% | 174 min | 167 min | 47.0 g | 50.1 g |
| 0.3 mm | 20% | 139 min | 135 min | 53.8 g | 55.6 g |
| 0.2 mm | 40% | 218 min | 213 min | 66.4 g | 69.2 g |

<details>
<summary>Good to know</summary>

- Each layer is a grid of distances to the edge of the part. A wall is just everywhere that's a certain distance in, so odd shapes and thin bits need nothing special.
- It leaves out anything thinner than about half a millimetre, because that's narrower than the line.
- The props under overhangs are simple upright strips. A proper slicer's snap off more cleanly.
- The saved file hasn't been run on a real printer. Look at it in your printer's own software first.
- Ours comes out a bit lighter, because PrusaSlicer lays bridges on thicker and fills more small gaps.

</details>

## Cut it open

![A 3D model with a cut through it, the shape of the cut, and a list of what's wrong](docs/images/cut.webp)

Cut a model at any height or angle and see exactly what's solid and what's a hole. It also finds what's wrong with it: gaps, faces that are there twice, and faces that are inside out. It can turn those round without moving anything.

If a cut lies right along a face, there's no telling what's solid, and it says so instead of guessing.

## Will the gauge go in?

![A gauge with one pin per hole drops into a good part, then jams on a part with one hole out of place](docs/images/gauge.webp)

No hole is ever drilled exactly where the drawing says. Factories check with a steel gauge that has a pin for every hole: if it drops in, the part's good. Download [`gauge/index.html`](gauge/index.html), drill a part, and see.

- The tolerances are read straight out of two real 3D files from NIST, the US measurement lab. There are 56, explained in plain words.
- Three gauges are designed from them, each with a [3D file and a drawing](gauge/gauges) a shop could work from.
- Aim for the smallest hole the drawing allows and 41% of parts pass. Aim for the largest and 92% do.

![A workshop drawing of a gauge with a table of pin positions and sizes](docs/images/gauge-drawing.png)

## Run it

The print and gauge pages need nothing. Cutting models open needs Python 3.13, Node 24 and a C++ compiler:

```sh
npm ci --ignore-scripts
python scripts/build_native.py --cxx g++-13
npm run build
python serve.py
```

Then open http://127.0.0.1:8914. On Windows, [this page](docs/RUNBOOK.md) says how to get a compiler.

## Checking it

- **Printing:** filled solid, the plastic adds up to within 3% of the part's real volume. Seven prints are compared with PrusaSlicer on every push, and our clock times PrusaSlicer's own files to within 1.5% of what it says.
- **Cutting:** thirteen cuts, 10,059 lines in all, are worked out again from the original file by separate code. They agree to 14 decimal places.
- **Gauges:** the best way to seat a part is found two different ways, and the tolerances are read by a second CAD library.
- It's built and tested on Linux and Windows, and a real browser uses all three pages.

```sh
python scripts/validate.py
python scripts/browser_checks.py   # needs playwright
python print/against.py            # needs prusa-slicer
pytest gauge/tests                 # needs gauge/requirements.txt
```

[How it's built](docs/ARCHITECTURE.md) · [How cutting handles awkward cases](docs/NUMERICAL_CONTRACT.md) · [Running and fixing it](docs/RUNBOOK.md) · [Where things came from](docs/PROVENANCE.md)

## Licences

The code is [MIT](LICENSE). NIST's files are public domain, and NIST doesn't endorse this. Fonts are Zen Tokyo Zoo, Onest and Archivo, under the SIL Open Font License.
