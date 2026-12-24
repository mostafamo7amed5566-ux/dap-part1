"""HTTP layer: one blueprint per section of the application."""
from flask import Flask


def register_blueprints(app: Flask) -> None:
    from . import cleaning, eda, explorer, export, main, preprocessing, visualization

    for module in (main, explorer, cleaning, eda, visualization, preprocessing, export):
        app.register_blueprint(module.bp)
