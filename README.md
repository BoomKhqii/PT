# PT

Project architecture and development plan: [Documentation](docs/README.md).

## Start PT in Visual Studio

Open the repository folder and select the Python environment you use for PT.
In Solution Explorer, right-click `launch.py` and choose **Set as Startup Item**.
Press **Ctrl+F5** to run, or **F5** to debug the launcher. From a terminal, run
`python launch.py`. Close any manually started PT server first.

The launcher starts FastAPI in development mode and waits up to three minutes
for the server to list PT's chat route in its API schema. It then opens the
desktop. This check sends no chat messages and does not test Ollama. Use **Quit** in PT
to stop both. If startup fails, check the console for the server error.
Both processes use the launcher's Python interpreter unless `PT_PYTHON` is
set to the path of a different Python executable.
