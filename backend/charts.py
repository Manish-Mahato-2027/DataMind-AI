from io import BytesIO
import threading

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib.ticker import FuncFormatter


_PLOT_LOCK = threading.Lock()
CHART_PALETTE = ("#326bff", "#8247f5", "#23b7c8", "#f49a27", "#40b981", "#f06b8c")


def render_chart(
    rows: list[dict],
    x_column: str,
    y_column: str,
    chart_type: str = "bar",
    currency: bool = False,
) -> bytes:
    if chart_type not in {"bar", "line", "pie"}:
        raise ValueError("Chart type must be bar, line or pie.")
    if not rows or len(rows) > 500:
        raise ValueError("Charts need between 1 and 500 rows.")

    frame = pd.DataFrame.from_records(rows)
    if x_column not in frame.columns or y_column not in frame.columns:
        raise ValueError("Choose chart fields that exist in the supplied rows.")

    values = pd.to_numeric(frame[y_column], errors="coerce")
    valid = values.notna() & np.isfinite(values)
    frame = frame.loc[valid].copy()
    values = values.loc[valid]
    if frame.empty:
        raise ValueError("The chart needs at least one valid numeric value.")

    labels = frame[x_column].astype("string").fillna("Missing").tolist()
    if chart_type == "pie":
        if len(frame) > 20:
            raise ValueError("Distribution charts support at most 20 categories.")
        if (values < 0).any() or values.sum() <= 0:
            raise ValueError("Distribution charts need non-negative values with a positive total.")

    with _PLOT_LOCK:
        sns.set_theme(style="whitegrid", palette="deep")
        figure_size = (6, 6) if chart_type == "pie" else (9, 5.5)
        figure, axis = plt.subplots(figsize=figure_size, dpi=120)
        try:
            if chart_type == "pie":
                axis.pie(
                    values,
                    autopct="%1.1f%%",
                    startangle=90,
                    colors=[CHART_PALETTE[index % len(CHART_PALETTE)] for index in range(len(frame))],
                    wedgeprops={"width": 0.45},
                    textprops={"fontsize": 8},
                )
                axis.axis("equal")
                if currency:
                    total = values.sum()
                    if total >= 10_000_000:
                        formatted_total = f"₹{total / 10_000_000:.3f} Cr"
                    elif total >= 100_000:
                        formatted_total = f"₹{total / 100_000:.2f} L"
                    else:
                        formatted_total = f"₹{total:,.0f}"
                    axis.text(
                        0,
                        0,
                        f"{formatted_total}\nTotal revenue",
                        ha="center",
                        va="center",
                        fontsize=9,
                        fontweight="bold",
                    )
            else:
                positions = np.arange(len(frame))
                if chart_type == "bar":
                    axis.bar(
                        positions,
                        values.to_numpy(),
                        color=[
                            CHART_PALETTE[index % len(CHART_PALETTE)]
                            for index in range(len(frame))
                        ],
                        width=0.72,
                    )
                else:
                    sns.lineplot(
                        x=positions,
                        y=values.to_numpy(),
                        marker="o",
                        color=CHART_PALETTE[0],
                        sort=False,
                        errorbar=None,
                        ax=axis,
                    )
                axis.set_xticks(positions, labels, rotation=25, ha="right")
                axis.set_xlabel(x_column)
                axis.set_ylabel(y_column)
                if currency:
                    axis.yaxis.set_major_formatter(
                        FuncFormatter(lambda value, _position: f"₹{value:,.0f}")
                    )
                sns.despine(ax=axis)

            figure.tight_layout()
            output = BytesIO()
            figure.savefig(output, format="png", facecolor="white", bbox_inches="tight")
            return output.getvalue()
        finally:
            plt.close(figure)
