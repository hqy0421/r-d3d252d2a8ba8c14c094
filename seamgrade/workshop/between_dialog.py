"""Modal dialog for creating a between-grade trial sample in the workbench."""

import tkinter as tk
from tkinter import ttk

from seamgrade.grade import between as core
from seamgrade.workshop.controls import number_text


class BetweenSampleDialog(tk.Toplevel):
    """Collect one actor measurement and its two adjacent source grades."""

    def __init__(self, owner, project, on_accept, on_cancel=None):
        super().__init__(owner)
        self.title("New between-grade sample · 新建档间试样")
        self.transient(owner)
        self.resizable(False, False)
        self.project = project
        self.on_accept = on_accept
        self.on_cancel = on_cancel
        self.destroyed = False

        frame = ttk.Frame(self, padding=13)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)

        pair = self._default_pair()
        self.name_var = tk.StringVar(value=f"Trial {len(project.samples) + 1}")
        self.measure_var = tk.StringVar(value=project.measures[0].name if project.measures
                                         else "Chest circumference")
        self.chart_var = tk.StringVar(value="")
        self.low_var = tk.StringVar(value=pair[0])
        self.high_var = tk.StringVar(value=pair[1])
        first_row = project.measures[0] if project.measures else None
        low_default = first_row.values[pair[0]] if first_row else 1020
        high_default = first_row.values[pair[1]] if first_row else 1080
        midpoint = round((low_default + high_default) / 2, 1)
        self.body_var = tk.StringVar(value=str(midpoint))
        self.low_mm_var = tk.StringVar(value=f"{low_default:g}")
        self.high_mm_var = tk.StringVar(value=f"{high_default:g}")
        self.status_var = tk.StringVar()

        self._row(frame, 0, "Sample name", self.name_var)
        self._row(frame, 1, "Same measurement (量体名称)", self.measure_var)

        chart_choices = ["Manual grade values"] + [f"{row.name} ({row.id})" for row in project.measures]
        self.chart_box = ttk.Combobox(frame, state="readonly", textvariable=self.chart_var,
                                      values=chart_choices, width=34)
        self._label(frame, 2, "Size-chart row")
        self.chart_box.grid(row=2, column=1, sticky="ew", pady=3)
        self.chart_box.current(0 if not project.measures else 1)
        self.chart_box.bind("<<ComboboxSelected>>", self._chart_selected)

        self.low_box = self._combo_row(frame, 3, "Lower adjacent grade", self.low_var,
                                       list(project.sizes))
        self.high_box = self._combo_row(frame, 4, "Upper adjacent grade", self.high_var,
                                        list(project.sizes))
        self._row(frame, 5, "Actor measurement mm", self.body_var)
        self._row(frame, 6, "Lower grade chart value mm", self.low_mm_var)
        self._row(frame, 7, "Upper grade chart value mm", self.high_mm_var)

        self.status_label = ttk.Label(frame, textvariable=self.status_var, wraplength=470,
                                     foreground="#a44835", justify="left")
        self.status_label.grid(row=8, column=0, columnspan=2, sticky="w", pady=(8, 6))

        actions = ttk.Frame(frame)
        actions.grid(row=9, column=0, columnspan=2, sticky="w")
        self.create_button = ttk.Button(actions, text="Create trial", command=self.submit)
        self.create_button.pack(side="left")
        ttk.Button(actions, text="Cancel", command=self.cancel).pack(side="left", padx=8)
        self.bind("<Escape>", lambda event: self.cancel())
        self.protocol("WM_DELETE_WINDOW", self.cancel)

        for variable in (self.name_var, self.measure_var, self.low_var, self.high_var,
                         self.body_var, self.low_mm_var, self.high_mm_var):
            variable.trace_add("write", lambda *args: self.refresh_placement())

        self.refresh_placement()
        self.wait_visibility()
        self.grab_set()
        self.name_entry.focus_set()

    def _default_pair(self):
        sizes = self.project.sizes
        if "M" in sizes and "L" in sizes and sizes.index("L") == sizes.index("M") + 1:
            return "M", "L"
        pairs = core.adjacent_pairs(sizes)
        base_index = sizes.index(self.project.base) if self.project.base in sizes else 0
        for low, high in pairs:
            if low == self.project.base:
                return low, high
        for low, high in pairs:
            if high == self.project.base:
                return low, high
        return pairs[0] if pairs else (sizes[0], sizes[-1])

    def _label(self, parent, row, text):
        ttk.Label(parent, text=text).grid(row=row, column=0, sticky="w", padx=(0, 10), pady=3)

    def _row(self, parent, row, title, variable):
        self._label(parent, row, title)
        entry = ttk.Entry(parent, textvariable=variable, width=36)
        entry.grid(row=row, column=1, sticky="ew", pady=3)
        if variable is self.name_var:
            self.name_entry = entry
        return entry

    def _combo_row(self, parent, row, title, variable, choices):
        self._label(parent, row, title)
        box = ttk.Combobox(parent, state="readonly", textvariable=variable, values=choices, width=34)
        box.grid(row=row, column=1, sticky="ew", pady=3)
        return box

    def _chart_selected(self, event=None):
        choice = self.chart_var.get()
        if not choice or choice == "Manual grade values":
            return
        row_id = choice[choice.rfind("(") + 1:choice.rfind(")")]
        row = self.project.measure_row(row_id)
        if row is None:
            return
        self.measure_var.set(row.name)
        low, high = self.low_var.get(), self.high_var.get()
        if low in row.values and high in row.values:
            self.low_mm_var.set(f"{row.values[low]:g}")
            self.high_mm_var.set(f"{row.values[high]:g}")
        self.refresh_placement()

    def _read_numbers(self):
        try:
            return (number_text(self.body_var.get(), "Actor measurement"),
                    number_text(self.low_mm_var.get(), "Lower grade value"),
                    number_text(self.high_mm_var.get(), "Upper grade value"))
        except ValueError:
            return None

    def refresh_placement(self):
        numbers = self._read_numbers()
        if numbers is None:
            self.status_label.configure(foreground="#a44835")
            self.status_var.set("Enter all three millimetre values as numbers.")
            return None
        body, low_mm, high_mm = numbers
        placement = core.evaluate_placement(body, low_mm, high_mm,
                                           self.low_var.get(), self.high_var.get(),
                                           self.measure_var.get())
        self.status_label.configure(foreground="#a44835" if placement.needs_prompt else "#2f5d3a")
        self.status_var.set(placement.message)
        return placement

    def submit(self):
        numbers = self._read_numbers()
        if numbers is None:
            self.status_label.configure(foreground="#a44835")
            self.status_var.set("Enter all three millimetre values as numbers.")
            return
        body, low_mm, high_mm = numbers
        placement = core.evaluate_placement(body, low_mm, high_mm,
                                             self.low_var.get(), self.high_var.get(),
                                             self.measure_var.get())
        self.status_label.configure(foreground="#a44835" if placement.needs_prompt else "#2f5d3a")
        self.status_var.set(placement.message)
        if placement.needs_prompt:
            return
        try:
            sample = core.make_sample(
                self.project,
                sample_id=core.next_sample_id(self.project.samples),
                name=self.name_var.get(),
                measure_name=self.measure_var.get(),
                measure=self._selected_measure_id(),
                low=self.low_var.get(),
                high=self.high_var.get(),
                body_mm=body,
                low_mm=low_mm,
                high_mm=high_mm)
            self.on_accept(sample)
        except (ValueError, TypeError) as exc:
            self.status_label.configure(foreground="#a44835")
            self.status_var.set(str(exc))
            return
        self.destroyed = True
        self.destroy()

    def _selected_measure_id(self):
        choice = self.chart_var.get()
        if choice and choice != "Manual grade values" and "(" in choice:
            return choice[choice.rfind("(") + 1:choice.rfind(")")]
        return ""

    def cancel(self):
        if self.destroyed:
            return
        self.destroyed = True
        self.destroy()
        if self.on_cancel is not None:
            self.on_cancel()
