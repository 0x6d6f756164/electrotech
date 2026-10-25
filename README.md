# Mini-projet : dimensionnement électrique BT et facture MT

    pip install -r requirements.txt
    pytest            # tests (no Qt needed for them)
    python demo.py    # console demo on the data center preset
    python main.py    # the GUI

## Architecture (MVC)

    MODEL       engine/   physics, pure Python: loads, cables, totals, compensation, analysis
                app/project.py   the state: source, circuits, target cos phi, last result
                app/fields.py    one line per table column: header + how to show / parse it
    VIEW        ui/main_window.ui + ui/main_window.py   passive: shows data, forwards clicks
                ui/circuit_table_model.py               Qt adapter between the table and project.circuits
                ui/plots.py                             matplotlib drawing (phasor diagrams)
    CONTROLLER  app/controller.py   handles user actions, edits the Project, tells the View what to show
                main.py             creates the three parts and connects them

    user clicks "Calculer" -> View forwards -> Controller.calculate()
        -> reads the form -> Project.calculate() -> engine.analyze() -> Controller.view.show_results()

    The controller and the model never import Qt, so tests/test_controller.py runs it with a fake view.

    data/     tables as JSON (cable capacities are PLACEHOLDERS, see the file)
    presets/  installations as JSON (data_center.json = prototype from the company schema)
