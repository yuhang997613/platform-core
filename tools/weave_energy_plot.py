
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
"""
weave_energy_plot.py — Visualization for Weave Summer energy efficiency report.
Generates:
  1. TOPS/W comparison bar chart (Weave vs industry chips)
  2. Scale efficiency curve (TOPS/W vs PCU count)
  3. Power breakdown pie chart (FABRIC_16x16)
  4. TOPS/W vs TOPS/mm² scatter plot (energy-density landscape)
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import os, sys
sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

from weave_energy import generate_report, COMPETITORS_LARGE, WORKLOADS

def main():
    report = generate_report()
    results = report["scales"]["FullMixed"]

    # ── Setup ──
    plt.rcParams.update({
        "font.size": 10,
        "axes.titlesize": 12,
        "axes.labelsize": 11,
        "figure.dpi": 150,
    })

    # ════════════════════════════════════════════════════════════════
    # Fig 1: TOPS/W comparison bar chart
    # ════════════════════════════════════════════════════════════════
    fig1, ax1 = plt.subplots(figsize=(12, 6))

    # Collect data for comparison
    weave_entries = []
    comp_entries = []
    for scale_name in ["TILE_2X2", "CLUSTER_4X4", "ISLAND_8X8", "FABRIC_16X16",
                        "SUPERFABRIC_32X32", "WAFER_64X64"]:
        r = results[scale_name]
        short = scale_name.replace("_", " ").title().replace("X2", "×2").replace("X4", "×4").replace("X8", "×8").replace("X16", "×16").replace("X32", "×32").replace("X64", "×64").replace("2X2", "2×2").replace("4X4", "4×4").replace("8X8", "8×8").replace("16X16", "16×16").replace("32X32", "32×32").replace("64X64", "64×64")
        # simpler: just use first word + mesh
        label = scale_name.split("_")[0].title() + " " + f"{int(r['total_pcus'])}p"
        weave_entries.append((label, r["tops_per_w"], r["total_pcus"]))

    for c in COMPETITORS_LARGE:
        if c.tops_per_w > 0 and c.total_tops > 0.001:  # skip near-zero
            short = c.name.split(" ")[0]
            if "H100" in c.name: short = "H100"
            elif "H200" in c.name: short = "H200"
            elif "v5e" in c.name: short = "TPUv5e"
            elif "v5p" in c.name: short = "TPUv5p"
            elif "MI300" in c.name: short = "MI300X"
            elif "WSE" in c.name: short = "WSE-3"
            elif "LPU" in c.name: short = "GroqLPU"
            elif "Bow" in c.name: short = "Bow-2000"
            elif "Wormhole" in c.name: short = "Wormhole"
            elif "Loihi" in c.name: short = "Loihi2"
            elif "TrueNorth" in c.name: short = "TrueNorth"
            elif "Apollo4" in c.name: short = "Apollo4"
            elif "Mythic" in c.name: short = "Mythic"
            elif "RISC-V" in c.name: short = "RISC-V"
            comp_entries.append((short, c.tops_per_w, c.process_nm, c.category))

    # Sort all by TOPS/W
    all_entries = [(l, tpw, "weave") for l, tpw, _ in weave_entries] + \
                  [(l, tpw, f"{nm}nm") for l, tpw, nm, _ in comp_entries]
    all_entries.sort(key=lambda x: x[1])

    labels = [e[0] for e in all_entries]
    values = [e[1] for e in all_entries]
    colors = ["#FF6B6B" if e[2] == "weave" else
              "#95E1D3" if "nm" in e[2] and int(e[2].replace("nm","")) <= 7 else
              "#F38181" if "nm" in e[2] and int(e[2].replace("nm","")) <= 12 else
              "#AA96DA" for e in all_entries]
    # Override: special chips
    for i, e in enumerate(all_entries):
        if "Loihi" in e[0] or "TrueNorth" in e[0] or "Mythic" in e[0] or "Apollo" in e[0]:
            colors[i] = "#FCBAD3"  # special/neuromorphic

    bars = ax1.barh(range(len(labels)), values, color=colors, edgecolor="#333", linewidth=0.5)
    ax1.set_yticks(range(len(labels)))
    ax1.set_yticklabels(labels, fontsize=9)
    ax1.set_xlabel("TOPS/W (INT16 equivalent)")
    ax1.set_title("Weave Summer vs Industry Chips — Energy Efficiency (TOPS/W)")
    ax1.set_xscale("log")
    ax1.set_xlim(0.3, 80)
    ax1.grid(axis="x", alpha=0.3, linestyle="--")
    ax1.axvline(x=8.29, color="#FF6B6B", linestyle=":", alpha=0.8, label="Weave FABRIC (8.29)")
    ax1.legend(fontsize=8, loc="lower right")

    # Add value labels
    for i, v in enumerate(values):
        ax1.text(v * 1.1, i, f"{v:.1f}", va="center", fontsize=8)

    plt.tight_layout()
    plt.savefig("weave_efficiency_comparison.png", bbox_inches="tight")
    plt.close()
    print("Saved: weave_efficiency_comparison.png")

    # ════════════════════════════════════════════════════════════════
    # Fig 2: Scale efficiency curve (TOPS/W vs PCU count, log-log)
    # ════════════════════════════════════════════════════════════════
    fig2, ax2 = plt.subplots(figsize=(9, 5.5))

    wl_colors = {
        "GeneralControl": "#95E1D3",
        "WaveInference": "#2EC4B6",
        "QuantumPhotonics": "#7209B7",
        "MatrixIntensive": "#F77F00",
        "FullMixed": "#E63946",
    }

    for wl_name in ["GeneralControl", "WaveInference", "QuantumPhotonics", "MatrixIntensive", "FullMixed"]:
        wl_results = report["scales"][wl_name]
        xs = []
        ys = []
        for scale_name in ["TILE_2X2", "CLUSTER_4X4", "ISLAND_8X8", "FABRIC_16X16",
                            "SUPERFABRIC_32X32", "WAFER_64X64", "ZEUS_256X256"]:
            r = wl_results[scale_name]
            xs.append(r["total_pcus"])
            ys.append(r["tops_per_w"])
        lw = 2.5 if wl_name == "FullMixed" else 1.5
        alpha = 1.0 if wl_name == "FullMixed" else 0.7
        ax2.plot(xs, ys, "o-", color=wl_colors[wl_name], label=wl_name,
                 linewidth=lw, alpha=alpha, markersize=6 if wl_name != "FullMixed" else 8)

    # Reference lines for industry chips at similar scale
    ax2.axhline(y=5.68, color="#888", linestyle="--", alpha=0.5, label="Cerebras WSE-3 (5nm)")
    ax2.axhline(y=3.0, color="#aaa", linestyle=":", alpha=0.5, label="Groq LPU v2 (5nm)")
    ax2.axhline(y=1.41, color="#ccc", linestyle="-.", alpha=0.5, label="NVIDIA H100 (4nm)")

    ax2.set_xscale("log")
    ax2.set_xlabel("Number of PCUs (log scale)")
    ax2.set_ylabel("TOPS/W (INT16 equivalent)")
    ax2.set_title("Weave Summer: Energy Efficiency vs Array Scale (22FDX, 1GHz)")
    ax2.set_ylim(0, 16)
    ax2.legend(fontsize=8, loc="lower right", ncol=2)
    ax2.grid(alpha=0.3, linestyle="--")

    # Annotate scales
    scale_labels = [(4, "TILE"), (16, "CLUSTER"), (64, "ISLAND"), (256, "FABRIC"),
                    (1024, "SUPER"), (4096, "WAFER"), (65536, "ZEUS")]
    fmixed = report["scales"]["FullMixed"]
    for sn, label in scale_labels:
        r = fmixed[[k for k in fmixed if fmixed[k]["total_pcus"] == sn][0]]
        ax2.annotate(label, (sn, r["tops_per_w"]), textcoords="offset points",
                     xytext=(5, 8), fontsize=7, alpha=0.7)

    plt.tight_layout()
    plt.savefig("weave_scale_efficiency.png", bbox_inches="tight")
    plt.close()
    print("Saved: weave_scale_efficiency.png")

    # ════════════════════════════════════════════════════════════════
    # Fig 3: Power + Area breakdown for FABRIC_16x16
    # ════════════════════════════════════════════════════════════════
    fig3, (ax3a, ax3b) = plt.subplots(1, 2, figsize=(12, 5))

    r = results["FABRIC_16X16"]
    # Power
    power_labels = ["PCU active", "PCU leakage", "NoC routers", "MoE routers",
                    "eMRAM L2", "Analog (TIA+ADC)", "Infra (clk/PDN/IO)", "SerDes"]
    power_vals = [r["pcu_active_mw"], r["pcu_leakage_mw"], r["noc_mw"], r["moe_mw"],
                  r["emram_mw"], r["analog_mw"], r["infra_mw"], r["serdes_mw"]]
    power_colors = ["#E63946", "#FFB4B4", "#457B9D", "#A8DADC", "#2A9D8F",
                    "#F4A261", "#264653", "#E9C46A"]
    # Filter out near-zero for cleaner pie
    p_labels = [l for l, v in zip(power_labels, power_vals) if v > 0.5]
    p_vals = [v for v in power_vals if v > 0.5]
    p_colors = [c for c, v in zip(power_colors, power_vals) if v > 0.5]
    wedges, texts, autotexts = ax3a.pie(p_vals, labels=p_labels, autopct="%1.0f%%",
                                         colors=p_colors, startangle=90,
                                         textprops={"fontsize": 8})
    ax3a.set_title(f"Power Breakdown — FABRIC 16×16\nTotal: {r['total_mw']:.0f} mW ({r['idle_mw']:.0f} mW idle)")

    # Area
    area_labels = ["PCU cores (L0 eMRAM)", "NoC routers", "MoE routers", "eMRAM L2 pool",
                   "Analog (TIA+ADC)", "Infra (clk/PDN/IO/sched)", "SerDes"]
    area_vals = [r["pcu_area_mm2"], r["noc_area_mm2"], r["moe_area_mm2"], r["emram_area_mm2"],
                 r["analog_area_mm2"], r["infra_area_mm2"], r["serdes_area_mm2"]]
    area_colors = ["#E63946", "#457B9D", "#A8DADC", "#2A9D8F", "#F4A261", "#264653", "#E9C46A"]
    wedges2, texts2, autotexts2 = ax3b.pie(area_vals, labels=area_labels, autopct="%1.0f%%",
                                            colors=area_colors, startangle=90,
                                            textprops={"fontsize": 8})
    ax3b.set_title(f"Area Breakdown — FABRIC 16×16\nTotal: {r['total_area_mm2']:.1f} mm² (22FDX)")

    plt.tight_layout()
    plt.savefig("weave_breakdown.png", bbox_inches="tight")
    plt.close()
    print("Saved: weave_breakdown.png")

    # ════════════════════════════════════════════════════════════════
    # Fig 4: TOPS/W vs TOPS/mm² scatter (energy-density landscape)
    # ════════════════════════════════════════════════════════════════
    fig4, ax4 = plt.subplots(figsize=(10, 7))

    # Plot competitors
    for c in COMPETITORS_LARGE:
        if c.tops_per_w > 0 and c.tops_per_mm2 > 0 and c.total_tops > 0.001:
            color = "#888"
            marker = "s"
            size = 60
            alpha = 0.7
            if "GPU" in c.category or "TPU" in c.category or "APU" in c.category:
                color = "#457B9D"
            elif "wafer" in c.category.lower():
                color = "#E63946"
                marker = "*"
                size = 200
            elif "neur" in c.category.lower():
                color = "#95E1D3"
            elif "MCU" in c.category:
                color = "#F4A261"
            elif "analog" in c.category.lower():
                color = "#7209B7"
                marker = "^"
                size = 100
            elif "dataflow" in c.category.lower() or "IPU" in c.category or "NOC" in c.category:
                color = "#2A9D8F"
            ax4.scatter(c.tops_per_mm2, c.tops_per_w, s=size, c=color, marker=marker,
                        alpha=alpha, edgecolors="#333", linewidth=0.5, zorder=3)
            short = c.name.split(" ")[0]
            if "H100" in c.name: short = "H100"
            elif "H200" in c.name: short = "H200"
            elif "v5e" in c.name: short = "TPUv5e"
            elif "v5p" in c.name: short = "TPUv5p"
            elif "MI300" in c.name: short = "MI300X"
            elif "WSE" in c.name: short = "WSE-3"
            elif "LPU" in c.name: short = "Groq"
            elif "Bow" in c.name: short = "Bow"
            elif "Wormhole" in c.name: short = "Wormhole"
            elif "Loihi" in c.name: short = "Loihi2"
            elif "TrueNorth" in c.name: short = "TrueNorth"
            elif "Apollo" in c.name: short = "Apollo4"
            elif "Mythic" in c.name: short = "Mythic"
            elif "RISC-V" in c.name: short = "RISC-V"
            ax4.annotate(short, (c.tops_per_mm2, c.tops_per_w),
                         textcoords="offset points", xytext=(5, 5), fontsize=7, alpha=0.8)

    # Plot Weave scales (FullMixed)
    weave_xs, weave_ys, weave_sizes, weave_labels = [], [], [], []
    for scale_name in ["TILE_2X2", "CLUSTER_4X4", "ISLAND_8X8", "FABRIC_16X16",
                        "SUPERFABRIC_32X32", "WAFER_64X64", "ZEUS_256X256"]:
        r = results[scale_name]
        weave_xs.append(r["tops_per_mm2"])
        weave_ys.append(r["tops_per_w"])
        weave_sizes.append(80 + np.log10(r["total_pcus"]) * 40)
        short = scale_name.split("_")[0]
        weave_labels.append(short)
    ax4.scatter(weave_xs, weave_ys, s=weave_sizes, c="#FF6B6B", marker="o",
                edgecolors="#333", linewidth=1.5, zorder=5, label="Weave Summer (22FDX)")
    for i, lbl in enumerate(weave_labels):
        ax4.annotate(lbl, (weave_xs[i], weave_ys[i]),
                     textcoords="offset points", xytext=(8, 5), fontsize=8,
                     color="#CC0000", fontweight="bold")
    # Connect Weave points
    ax4.plot(weave_xs, weave_ys, "--", color="#FF6B6B", alpha=0.5, linewidth=1.5, zorder=4)

    ax4.set_xscale("log")
    ax4.set_yscale("log")
    ax4.set_xlabel("TOPS/mm² (Compute Density, log)")
    ax4.set_ylabel("TOPS/W (Energy Efficiency, log)")
    ax4.set_title("Energy-Density Landscape: Weave Summer vs Industry")
    ax4.grid(alpha=0.3, linestyle="--", which="both")
    ax4.legend(fontsize=9, loc="upper left")

    # Add quadrant labels
    ax4.text(0.02, 0.98, "High efficiency\nLow density", transform=ax4.transAxes,
             fontsize=8, va="top", alpha=0.5, style="italic")
    ax4.text(0.98, 0.98, "Ideal:\nhigh TOPS/W + high TOPS/mm²", transform=ax4.transAxes,
             fontsize=8, va="top", ha="right", alpha=0.5, style="italic")

    plt.tight_layout()
    plt.savefig("weave_energy_density.png", bbox_inches="tight")
    plt.close()
    print("Saved: weave_energy_density.png")

    print("\nAll plots generated.")

if __name__ == "__main__":
    main()
