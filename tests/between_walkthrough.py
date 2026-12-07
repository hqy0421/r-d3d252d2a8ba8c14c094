"""Exercise the between-grade trial workflow under a real or virtual display.

Scenario (see the workshop request):
  * create one trial from the adjacent M/L grades of the chest measurement;
  * an actor value outside the M-L gap is prompted and rejected;
  * editing L's back side-curve handle refreshes the trial's walk and sheet
    at the same time;
  * save, reopen and confirm the sheet still names M and L;
  * the original M and L patterns still export on their own.
"""

import argparse
from pathlib import Path
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch
import xml.etree.ElementTree as ET

from seamgrade import model
from seamgrade.desk import Desk, SAMPLE


def choose(root, box, value):
    box.set(value)
    box.event_generate("<<ComboboxSelected>>")
    root.update()


def button(frame, name):
    for child in frame.winfo_children():
        if isinstance(child, ttk.Button) and child.cget("text") == name:
            return child
        found = button(child, name)
        if found is not None:
            return found
    return None


def check(directory):
    directory.mkdir(parents=True, exist_ok=True)
    root = tk.Tk()
    root.geometry("1280x800")
    try:
        app = Desk(root, model.load(SAMPLE))
        root.update()
        assert root.winfo_ismapped() and len(app.canvas.find_all()) >= 20
        # The supplied jacket opens on the base grade exactly as before.
        assert app.proof.size == "M" and app.walk_label.get().startswith("Fits")
        assert app.sample_box["values"][-1] == "New between-grade trial…"

        dialog = app.new_sample_dialog()
        root.update()
        assert dialog.winfo_ismapped()

        # A measurement that cannot land uniquely inside the M-L gap prompts.
        dialog.body_var.set("1120")
        root.update()
        verdict = dialog.refresh_placement()
        assert verdict.needs_prompt and "不落在" in dialog.status_var.get()
        dialog.create_button.invoke()
        root.update()
        assert dialog.winfo_exists() == 1 and app.active_sample is None

        # The real actor measurement (1050 mm) sits halfway between M 1020 and L 1080.
        dialog.name_var.set("Actor trial")
        dialog.measure_var.set("Chest circumference (body)")
        dialog.low_var.set("M")
        dialog.high_var.set("L")
        dialog.body_var.set("1050")
        dialog.low_mm_var.set("1020")
        dialog.high_mm_var.set("1080")
        root.update()
        dialog.create_button.invoke()
        root.update()
        assert not dialog.winfo_exists()
        sample = app.active_sample
        assert sample is not None and sample.token == "M+L"
        assert app.view_mode == "sample" and app.proof.size == "M+L"
        assert "t=0.500" in app.sample_place.get()
        before_walk = app.walk_label.get()
        assert before_walk.startswith("Review") and "Δ +6.84" in before_walk
        assert len(app.stations.get_children()) == 2

        # Edit one source grade's curve handle while the trial stays on screen.
        choose(root, app.sample_source_box, "L")
        choose(root, app.piece_box, app.piece_box["values"][1])  # Jacket back
        choose(root, app.point_box, "side-curve")
        assert app.point_label.get().startswith("Base-relative ΔX")
        assert app.dx.get() == "-48" and app.dy.get() == "7"
        app.x_entry.delete(0, "end")
        app.x_entry.insert(0, "0")  # README correction: ΔX -48 -> 0
        app.point_button.invoke()
        root.update()

        # The trial's paper geometry and walking tape updated together.
        assert app.view_mode == "sample"
        assert app.proof.pieces["back"].points["side-curve"] == (-26.0, 83.5)
        assert app.walk_label.get().startswith("Fits")
        assert "Δ +0.00" in app.walk_label.get()
        assert len(app.stations.get_children()) == 2
        assert len(app.canvas.find_all()) >= 30
        assert "t=0.500" in app.status.get()

        project_path = directory / "actor-trial.json"
        sample_svg = directory / "actor-trial-M+L.svg"
        m_svg = directory / "lantern-M.svg"
        l_svg = directory / "lantern-L.svg"
        with patch("seamgrade.desk.filedialog.asksaveasfilename",
                   side_effect=[str(project_path)]):
            button(app, "Save project").invoke()
        with patch("seamgrade.desk.filedialog.asksaveasfilename",
                   return_value=str(sample_svg)):
            button(app, "Export SVG…").invoke()
        root.update()

        saved = model.load(project_path)
        assert len(saved.samples) == 1
        stored = saved.samples[0]
        assert (stored.low, stored.high, stored.body_mm, stored.measure) == (
            "M", "L", 1050.0, "chest")
        assert stored.low_mm == 1020.0 and stored.high_mm == 1080.0
        # The edited L handle was persisted in its own grade layer.
        assert saved.offset("L", "back", "side-curve") == (0.0, 7.0)

        sheet = ET.parse(sample_svg).getroot()
        assert sheet.attrib["data-between"] == "M,L"
        assert len(sheet.findall("s:g[@data-size='M+L']",
                                 {"s": "http://www.w3.org/2000/svg"})) == 3
        texts = " ".join(node.text or "" for node in sheet.findall(
            ".//{http://www.w3.org/2000/svg}text"))
        assert "档间试样" in texts and "1050" in texts and "t=0.500" in texts
        scale = sheet.find("s:line[@class='scale-reference']",
                           {"s": "http://www.w3.org/2000/svg"})
        assert float(scale.attrib["x2"]) - float(scale.attrib["x1"]) == 100

        # Reopen: the saved project lists the trial; selecting it shows the pair.
        with patch("seamgrade.desk.filedialog.askopenfilename",
                   return_value=str(project_path)):
            button(app, "Open project…").invoke()
        root.update()
        assert len(app.project.samples) == 1
        choose(root, app.sample_box, app.sample_box["values"][0])
        root.update()
        assert app.proof.size == "M+L"
        assert "t=0.500" in app.sample_place.get()
        assert app.walk_label.get().startswith("Fits")

        # The original grade patterns still come out on their own.
        choose(root, app.size_box, "M")
        root.update()
        assert app.proof.size == "M" and app.walk_label.get().startswith("Fits")
        with patch("seamgrade.desk.filedialog.asksaveasfilename", return_value=str(m_svg)):
            button(app, "Export SVG…").invoke()
        choose(root, app.size_box, "L")
        root.update()
        assert app.proof.size == "L"
        assert app.proof.pieces["back"].points["side-curve"] == (-26, 87)
        assert app.walk_label.get().startswith("Fits")
        with patch("seamgrade.desk.filedialog.asksaveasfilename", return_value=str(l_svg)):
            button(app, "Export SVG…").invoke()
        root.update()

        for path, size in ((m_svg, "M"), (l_svg, "L")):
            grade_sheet = ET.parse(path).getroot()
            assert "data-between" not in grade_sheet.attrib
            assert len(grade_sheet.findall(
                f"s:g[@data-size='{size}']", {"s": "http://www.w3.org/2000/svg"})) == 3

        print(f"Tk {root.tk.call('info', 'patchlevel')} canvas={len(app.canvas.find_all())}")
        print("Between trial PASS: prompt out-of-gap -> create M/L t=0.5 -> edit L handle "
              "-> trial walk+sheet update -> save/reopen keeps M,L provenance -> M/L export")
        print(f"Trial sheet {sample_svg}")
        print(f"Grade sheets {m_svg} and {l_svg}")
    finally:
        root.destroy()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    check(parser.parse_args().out)
