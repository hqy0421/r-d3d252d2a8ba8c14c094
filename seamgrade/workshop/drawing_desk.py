"""Tk desktop workbench for editing deltas, walking seams and exporting patterns."""

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from seamgrade import model, patterns, walking
from seamgrade.grade import between as between_core
from seamgrade.workshop.between_dialog import BetweenSampleDialog


SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "lantern.json"
INK = "#203443"
PAPER = "#f8faf8"
SEW = "#396e94"
MARK = "#a34b31"
PAIR = ("#7b4ea3", "#137d6a")
GOOD = "#2f5d3a"
NEW_SAMPLE_CHOICE = "New between-grade trial…"


class Desk(ttk.Frame):
    def __init__(self, root, project, path=None):
        super().__init__(root, padding=12)
        self.root = root
        self.project = project
        self.path = path
        self.dirty = False
        self.proof = None
        self.point = tk.StringVar()
        self.dx, self.dy = tk.StringVar(), tk.StringVar()
        self.reverse = tk.BooleanVar()
        self.tolerance = tk.StringVar(value="1")
        self.distance = tk.DoubleVar(value=0)
        self.status = tk.StringVar()
        self.point_label = tk.StringVar()
        self.walk_label = tk.StringVar()
        self.sample_place = tk.StringVar()
        self.view_mode = "size"
        self.active_sample = None
        self.sample_dialog = None
        self.pack(fill="both", expand=True)
        self.make_ui()
        self.reset_project()
        root.protocol("WM_DELETE_WINDOW", self.close)

    def make_ui(self):
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("Heading.TLabel", font=("TkDefaultFont", 12, "bold"), foreground=INK)

        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 10))
        for title, action in (("Open project…", self.open_dialog),
                              ("Save project", self.save_dialog),
                              ("Save as…", lambda: self.save_dialog(save_as=True)),
                              ("Export SVG…", self.export_dialog)):
            ttk.Button(bar, text=title, command=action).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="Open workroom…", command=self.open_workroom).pack(side="left", padx=(0, 6))
        ttk.Label(bar, text="Size").pack(side="left", padx=(16, 6))
        self.size_box = ttk.Combobox(bar, state="readonly", width=8)
        self.size_box.pack(side="left")
        self.size_box.bind("<<ComboboxSelected>>", self.size_changed)

        viewport = ttk.Panedwindow(self, orient="horizontal")
        viewport.pack(fill="both", expand=True)
        preview = ttk.Frame(viewport)
        viewport.add(preview, weight=4)
        panel = ttk.Frame(viewport, padding=(12, 2, 0, 2))
        viewport.add(panel, weight=1)

        self.canvas = tk.Canvas(preview, width=690, height=520, bg=PAPER, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self.draw)
        ttk.Label(preview, text="Solid · cut     Dashed · sew     Rust · notch     Purple / teal · paired walk").pack(
            anchor="w", pady=(6, 0))

        ttk.Label(panel, text="Grading points", style="Heading.TLabel").pack(anchor="w")
        self.piece_box = self.combo(panel, self.piece_changed)
        self.point_box = self.combo(panel, self.point_changed, self.point)
        ttk.Label(panel, textvariable=self.point_label).pack(anchor="w", pady=(4, 0))
        coords = ttk.Frame(panel)
        coords.pack(fill="x", pady=4)
        self.x_entry = ttk.Entry(coords, width=9, textvariable=self.dx)
        self.y_entry = ttk.Entry(coords, width=9, textvariable=self.dy)
        self.x_entry.pack(side="left", padx=(0, 4))
        self.y_entry.pack(side="left")
        self.point_button = ttk.Button(coords, text="Apply", command=self.apply_point)
        self.point_button.pack(side="left", padx=4)

        ttk.Separator(panel).pack(fill="x", pady=10)
        ttk.Label(panel, text="Between-grade trial · 档间试样",
                   style="Heading.TLabel").pack(anchor="w")
        self.sample_box = self.combo(panel, self.sample_changed)
        sample_actions = ttk.Frame(panel)
        sample_actions.pack(fill="x", pady=(2, 0))
        ttk.Button(sample_actions, text="New trial…", command=self.new_sample_dialog).pack(side="left")
        ttk.Button(sample_actions, text="Delete", command=self.delete_sample).pack(side="left", padx=6)
        ttk.Label(sample_actions, text="Edit handles of").pack(side="left")
        self.sample_source_box = ttk.Combobox(sample_actions, state="readonly", width=5)
        self.sample_source_box.pack(side="left", padx=(4, 0))
        self.sample_source_box.bind("<<ComboboxSelected>>", self.sample_source_changed)
        self.sample_place_label = ttk.Label(panel, textvariable=self.sample_place,
                                             wraplength=300, justify="left")
        self.sample_place_label.pack(anchor="w", pady=(4, 0))

        ttk.Separator(panel).pack(fill="x", pady=10)
        ttk.Label(panel, text="Seam walk", style="Heading.TLabel").pack(anchor="w")
        self.match_box = self.combo(panel, self.match_changed)
        ttk.Label(panel, text="First edge / Second edge").pack(anchor="w")
        self.left_box = self.combo(panel)
        self.right_box = self.combo(panel)
        opts = ttk.Frame(panel)
        opts.pack(fill="x", pady=4)
        ttk.Checkbutton(opts, text="Reverse second edge", variable=self.reverse).pack(side="left")
        ttk.Entry(opts, width=5, textvariable=self.tolerance).pack(side="left", padx=(4, 2))
        ttk.Label(opts, text="mm").pack(side="left")
        self.pair_button = ttk.Button(panel, text="Apply pairing", command=self.apply_match)
        self.pair_button.pack(anchor="w")
        ttk.Label(panel, textvariable=self.walk_label, wraplength=300).pack(anchor="w", pady=(6, 0))
        self.stations = ttk.Treeview(panel, columns=("left", "right", "delta"), height=5)
        self.stations.heading("#0", text="Notch")
        self.stations.column("#0", width=96, minwidth=60)
        for key, title in (("left", "First"), ("right", "Second"), ("delta", "Δ mm")):
            self.stations.heading(key, text=title)
            self.stations.column(key, width=60, anchor="e")
        self.stations.pack(fill="x", pady=(5, 0))
        self.slider = ttk.Scale(panel, variable=self.distance, from_=0, to=1, command=self.walk_cursor)
        self.slider.pack(fill="x", pady=(8, 0))
        self.cursor_label = ttk.Label(panel)
        self.cursor_label.pack(anchor="w")
        ttk.Separator(self).pack(fill="x", pady=(10, 5))
        ttk.Label(self, textvariable=self.status, wraplength=950).pack(fill="x", anchor="w")

    def combo(self, parent, callback=None, variable=None):
        box = ttk.Combobox(parent, state="readonly", textvariable=variable, width=31)
        box.pack(fill="x", pady=(2, 3))
        if callback:
            box.bind("<<ComboboxSelected>>", callback)
        return box

    def reset_project(self):
        self.size_box["values"] = self.project.sizes
        self.size_box.set(self.project.base)
        self.piece_ids = tuple(self.project.pieces)
        self.piece_box["values"] = [f"{self.project.pieces[key].name} · {key}" for key in self.piece_ids]
        self.piece_box.current(0)
        self.bindings = tuple(model.Side(piece.id, edge.id)
                              for piece in self.project.pieces.values() for edge in piece.edges)
        for box in (self.left_box, self.right_box):
            box["values"] = [f"{side.piece} / {side.edge}" for side in self.bindings]
        self.active_sample = None
        self.view_mode = "size"
        self.sample_place.set("")
        self.refresh_samples()
        self.refresh_matches()
        self.piece_changed()
        self.size_changed()
        if self.project.samples:
            self.status.set(
                f"{len(self.project.samples)} between-grade trial(s) stored · "
                "choose one in the trial panel to reopen its M+L sheet and provenance")

    def sample_label(self, sample):
        return f"{sample.name} · {sample.range_label} · {sample.body_mm:g} mm"

    def refresh_samples(self, select_id=None):
        labels = [self.sample_label(row) for row in self.project.samples] + [NEW_SAMPLE_CHOICE]
        self.sample_box["values"] = labels
        self.sample_source_box["values"] = ()
        self.sample_source_box.set("")
        if select_id is not None:
            index = next((i for i, row in enumerate(self.project.samples) if row.id == select_id), None)
            if index is not None:
                self.sample_box.current(index)
                self.activate_sample(self.project.samples[index])
                return
        if self.active_sample is not None:
            index = next((i for i, row in enumerate(self.project.samples)
                          if row.id == self.active_sample.id), None)
            if index is not None:
                self.sample_box.current(index)
                return
        self.sample_box.set("")

    def sample_changed(self, event=None):
        index = self.sample_box.current()
        if index < 0:
            return
        if index == len(self.project.samples):
            self.new_sample_dialog()
            self.restore_sample_box()
            return
        self.activate_sample(self.project.samples[index])

    def restore_sample_box(self):
        if self.active_sample is not None and any(
                row.id == self.active_sample.id for row in self.project.samples):
            index = next(i for i, row in enumerate(self.project.samples)
                         if row.id == self.active_sample.id)
            self.sample_box.current(index)
        else:
            self.sample_box.set("")

    def new_sample_dialog(self):
        self.sample_dialog = BetweenSampleDialog(
            self.root, self.project, self.accept_new_sample,
            on_cancel=self.restore_sample_box)
        return self.sample_dialog

    def accept_new_sample(self, sample):
        revised = self.project.add_sample(sample)
        self.project = revised
        self.dirty = True
        self.refresh_samples(select_id=sample.id)
        self.update_status()

    def delete_sample(self):
        target = self.active_sample
        if target is None:
            index = self.sample_box.current()
            if 0 <= index < len(self.project.samples):
                target = self.project.samples[index]
        if target is None:
            self.status.set("Select a between-grade trial to delete.")
            return
        if not messagebox.askyesno(
                "Delete trial",
                f"Remove the trial {target.name!r} ({target.low}–{target.high})?\n"
                "The two source size grades and their patterns are kept.",
                parent=self.root):
            return
        self.project = self.project.remove_sample(target.id)
        self.dirty = True
        self.active_sample = None
        self.view_mode = "size"
        self.sample_place.set("")
        self.refresh_samples()
        self.size_changed()

    def sample_source_changed(self, event=None):
        source = self.sample_source_box.get()
        if self.active_sample is not None and source in (self.active_sample.low, self.active_sample.high):
            # The point editor edits this source grade while the trial stays on screen.
            self.size_box.set(source)
            self.point_changed()

    def activate_sample(self, sample):
        self.active_sample = sample
        self.view_mode = "sample"
        placement = between_core.sample_placement(sample)
        self.sample_place_label.configure(foreground=MARK if placement.needs_prompt else GOOD)
        self.sample_place.set(placement.message)
        sources = [sample.low, sample.high]
        self.sample_source_box["values"] = sources
        source = self.size_box.get() if self.size_box.get() in sources else sample.high
        self.sample_source_box.set(source)
        self.size_box.set(source)
        self.point_changed()
        self.reload_active_view()

    def build_active_proof(self):
        if self.view_mode == "sample" and self.active_sample is not None:
            return patterns.prepare_between(self.project, self.active_sample)
        return patterns.prepare(self.project, self.size_box.get())

    def reload_active_view(self):
        self.proof = self.build_active_proof()
        self.distance.set(0)
        self.refresh_walk()
        self.draw()

    def refresh_matches(self, select=0):
        self.match_box["values"] = [row.name + " · " + row.id for row in self.project.matches] + ["New pairing…"]
        self.match_box.current(select)
        self.match_changed()

    def piece_changed(self, event=None):
        key = self.piece_ids[self.piece_box.current()]
        self.point_box["values"] = tuple(self.project.pieces[key].points)
        self.point_box.current(0)
        self.point_changed()

    def size_changed(self, event=None):
        # The top Size selector is the grade editor; choosing a real grade
        # returns the canvas to that grade's own proof.
        self.view_mode = "size"
        self.active_sample = None
        self.sample_place.set("")
        self.sample_place_label.configure(foreground=INK)
        self.sample_box.set("")
        self.distance.set(0)
        self.point_changed()
        self.proof = patterns.prepare(self.project, self.size_box.get())
        self.refresh_walk()

    def point_changed(self, event=None):
        key = self.piece_ids[self.piece_box.current()]
        point = self.point.get()
        size = self.size_box.get()
        base = size == self.project.base
        x, y = self.project.pieces[key].points[point] if base else self.project.offset(size, key, point)
        self.point_label.set("Base X / Y (mm)" if base else "Base-relative ΔX / ΔY (mm)")
        self.dx.set(f"{x:.8g}")
        self.dy.set(f"{y:.8g}")
        self.draw()

    def apply_point(self):
        try:
            value = (float(self.dx.get()), float(self.dy.get()))
            key = self.piece_ids[self.piece_box.current()]
            edited_size = self.size_box.get()
            revised = self.project.edit_point(edited_size, key, self.point.get(), value)
        except ValueError as exc:
            self.status.set(str(exc))
            return
        self.project = revised
        self.dirty = True
        if self.view_mode == "sample" and self.active_sample is not None:
            # The trial is a live blend of both grade layers: rebuilding here
            # refreshes its walking tape and cutting sheet in the same action.
            self.point_changed()
            self.reload_active_view()
            self.update_status()
        else:
            self.size_changed()

    def selected_match(self):
        index = self.match_box.current()
        return self.project.matches[index] if 0 <= index < len(self.project.matches) else None

    def match_changed(self, event=None):
        row = self.selected_match()
        left = self.bindings.index(row.left) if row else 0
        right = self.bindings.index(row.right) if row else next(
            (index for index, side in enumerate(self.bindings) if side.piece != self.bindings[0].piece), 0)
        self.left_box.current(left)
        self.right_box.current(right)
        self.reverse.set(row.reverse if row else False)
        self.tolerance.set(str(row.tolerance if row else 1))
        self.distance.set(0)
        self.refresh_walk()

    def apply_match(self):
        try:
            row = self.selected_match()
            left = self.bindings[self.left_box.current()]
            right = self.bindings[self.right_box.current()]
            if row is None:
                counter = 1
                ids = {entry.id for entry in self.project.matches}
                while f"pair-{counter}" in ids:
                    counter += 1
                key, name = f"pair-{counter}", f"{left.edge} to {right.edge}"
            else:
                key, name = row.id, row.name
            row = model.Match(key, name, left, right, self.reverse.get(), float(self.tolerance.get()))
            revised = self.project.edit_match(row)
        except ValueError as exc:
            self.status.set(str(exc))
            return
        self.project = revised
        self.dirty = True
        self.proof = self.build_active_proof()
        self.refresh_matches(len(self.project.matches) - 1)

    def refresh_walk(self):
        if not self.proof or self.proof.project is not self.project:
            return
        for item in self.stations.get_children():
            self.stations.delete(item)
        row = self.selected_match()
        walk = self.proof.walks.get(row.id) if row else None
        if walk:
            review = "Fits" if walk.fits else "Review"
            self.walk_label.set(f"{review} · {walk.left_length:.2f} / {walk.right_length:.2f} mm"
                                f" · Δ {walk.difference:+.2f} mm")
            for station in walk.stations:
                values = ["—" if value is None else f"{value:.2f}"
                          for value in (station.left, station.right, station.difference)]
                self.stations.insert("", "end", text=station.name, values=values)
            self.slider.state(["!disabled"])
            self.slider.configure(to=min(walk.left_length, walk.right_length))
        else:
            self.walk_label.set("Choose two edges and apply the pairing.")
            self.slider.state(["disabled"])
        self.update_status()
        self.walk_cursor()

    def update_status(self):
        self.root.title(f"SeamGrade | {self.project.name}{' *' if self.dirty else ''}")
        if self.proof.issues:
            details = " · ".join(f"{key}: {error}" for key, error in self.proof.issues.items())
            self.status.set(f"Export blocked · {details}")
        elif self.view_mode == "sample" and self.active_sample is not None:
            sample = self.active_sample
            placement = between_core.sample_placement(sample)
            review = sum(not walk.fits for walk in self.proof.walks.values())
            prompt = " · 量体档间提示: " + placement.message if placement.needs_prompt else ""
            self.status.set(
                f"档间试样 {sample.name} · {sample.token} · t={sample.factor:.3f} · "
                f"{len(self.proof.cuts)} cut pieces · {review} seam(s) to review{prompt}")
        else:
            review = sum(not walk.fits for walk in self.proof.walks.values())
            self.status.set(f"{self.proof.size} · {len(self.proof.cuts)} cut pieces · {review} seam(s) to review")

    def walk_cursor(self, value=None):
        self.cursor_label.configure(text=f"From paired start · {self.distance.get():.1f} mm")
        self.draw()

    def draw(self, event=None):
        if self.proof is None:
            return
        canvas = self.canvas
        canvas.delete("all")
        if self.view_mode == "sample" and self.active_sample is not None:
            sample = self.active_sample
            placement = between_core.sample_placement(sample)
            banner_color = MARK if placement.needs_prompt else INK
            canvas.create_text(
                10, 7, anchor="nw", fill=banner_color,
                font=("TkDefaultFont", 9, "bold"),
                text=f"档间试样 {sample.name}  ·  {sample.low}–{sample.high}  (sources stay editable)")
            factor = placement.factor if placement.factor is not None else sample.factor
            canvas.create_text(
                10, 23, anchor="nw", fill=banner_color, font=("TkDefaultFont", 8),
                text=(f"同一种量体「{sample.measure_name}」 {sample.body_mm:g} mm  =  "
                      f"{sample.low} {sample.low_mm:g} ↔ {sample.high} {sample.high_mm:g} mm"
                      f"   ·   t={factor:.3f}" if factor is not None
                      else f"同一种量体「{sample.measure_name}」 档值相同，无法唯一取形"))
        offsets, width, height = patterns.arrange(self.proof)
        w, h = max(canvas.winfo_width(), 2), max(canvas.winfo_height(), 2)
        zoom = max(0.001, min((w - 20) / width, (h - 26) / height))
        origin_x, origin_y = (w - width * zoom) / 2, (h - height * zoom) / 2
        selected = self.piece_ids[self.piece_box.current()]

        def xy(key, point):
            dx, dy = offsets[key]
            return origin_x + zoom * (point[0] + dx), origin_y + zoom * (point[1] + dy)

        def coords(key, points):
            return [value for point in points for value in xy(key, point)]

        for key, piece in self.proof.pieces.items():
            cut = self.proof.cuts.get(key)
            shape = cut.contour if cut else tuple(piece.points.values())
            x0, y0, _, _ = patterns.bounds(shape)
            x, y = xy(key, (x0, y0))
            canvas.create_text(x, y - 14, text=f"{piece.piece.name}  ·  {piece.size}", anchor="w",
                               fill=INK)
            if cut:
                canvas.create_polygon(*coords(key, cut.contour), fill="white",
                                      outline=INK, width=2 if key == selected else 1)
                for notch in cut.notches:
                    canvas.create_line(*coords(key, (notch.tip, notch.rim)), fill=MARK, width=2)
                    x, y = xy(key, notch.stitch_point)
                    canvas.create_text(x + 3, y - 3, text=notch.name, anchor="sw", fill=MARK)
            for trace in piece.traces.values():
                if len(trace.points) > 1:
                    canvas.create_line(*coords(key, trace.points), fill=SEW if cut else MARK, dash=(4, 3))

        row = self.selected_match()
        if row and row.id in self.proof.walks:
            pair_points = walking.walk_positions(row, self.proof.pieces, self.distance.get())
            for index, (side, point) in enumerate(zip((row.left, row.right), pair_points)):
                trace = self.proof.pieces[side.piece].traces[side.edge]
                points = trace.points[::-1] if index == 1 and row.reverse else trace.points
                if len(points) > 1:
                    canvas.create_line(*coords(side.piece, points), fill=PAIR[index], width=2, arrow="last")
                x, y = xy(side.piece, point)
                canvas.create_oval(x - 5, y - 5, x + 5, y + 5, outline=PAIR[index], fill="white", width=2)

        active = self.proof.pieces[selected]
        for name, point in active.points.items():
            x, y = xy(selected, point)
            highlight = name == self.point.get()
            handle = canvas.create_rectangle(x - 4, y - 4, x + 4, y + 4,
                                             fill=INK if highlight else "white", outline=INK)
            canvas.tag_bind(handle, "<Button-1>", lambda _, n=name: self.choose_point(n))

    def choose_point(self, name):
        self.point.set(name)
        self.point_changed()

    def confirm_close(self):
        return not self.dirty or messagebox.askyesno(
            "Unsaved pattern edits", "Discard the unsaved project edits?", parent=self.root)

    def close(self):
        if self.confirm_close():
            self.root.destroy()

    def open_workroom(self):
        from seamgrade.workshop.workroom import Workroom

        drawer = Workroom(self.root, self.project, self.size_box.get())
        drawer.wait_visibility()
        drawer.grab_set()
        return drawer

    def open_path(self, path):
        project = model.load(path)
        self.project, self.path, self.dirty = project, path, False
        self.proof = None
        self.reset_project()

    def save_path(self, path):
        model.save(self.project, path)
        self.path, self.dirty = path, False
        self.update_status()
        self.status.set(f"Saved {path.name} · working size {self.proof.size}")

    def export_path(self, path):
        patterns.export(self.proof, path)
        review = sum(not walk.fits for walk in self.proof.walks.values())
        self.status.set(f"Exported {path.name} · {self.proof.size} · {review} seam(s) to review")

    def open_dialog(self):
        if not self.confirm_close():
            return
        path = filedialog.askopenfilename(parent=self.root, filetypes=[("SeamGrade JSON", "*.json")])
        if path:
            self.run_file_action(self.open_path, Path(path))

    def save_dialog(self, save_as=False):
        path = self.path
        if save_as or path is None:
            choice = filedialog.asksaveasfilename(parent=self.root, defaultextension=".json",
                                                  filetypes=[("SeamGrade JSON", "*.json")])
            if not choice:
                return
            path = Path(choice)
        self.run_file_action(self.save_path, path)

    def export_dialog(self):
        if self.proof.issues:
            messagebox.showerror("Cannot export", self.status.get(), parent=self.root)
            return
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=".svg",
                                           initialfile=f"pattern-{self.proof.size}.svg",
                                           filetypes=[("SVG pattern", "*.svg")])
        if path:
            self.run_file_action(self.export_path, Path(path))

    def run_file_action(self, action, path):
        try:
            action(path)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Pattern file", str(exc), parent=self.root)


def main():
    root = tk.Tk()
    root.geometry("1150x720")
    root.minsize(870, 630)
    Desk(root, model.load(SAMPLE))
    root.mainloop()
