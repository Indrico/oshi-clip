# Contributing

Fork the repository, create a branch and install the checkout in a virtual environment. The core test suite needs Python, Pillow and FFmpeg with libass and libx264. It does not need account credentials, network access or a GPU.

```sh
python -m pip install -e .
oshi-clip doctor
python -m unittest discover -s tests -v
python examples/demo.py --encoder cpu
```

For a rendering change, inspect the preview grid, check an example in each orientation and report the platform and encoder. For a new layout, see [template authoring](docs/templates.md). For language improvements, include a short original fixture with expected text and timing.

Keep sample files small and reproducible. Do not commit downloads, private paths, browser state, chat dumps or production footage. Document dependencies and license requirements. Submit a pull request explaining the user-facing change and how you tested it. Contributions to this project are under the MIT license.
