import { useEffect, useRef } from "react";

/** Bar or pie chart of a closed poll's results. */
interface ChartDisplayProps {
  chartType: "bar" | "pie";
  chartData: {
    labels: string[];
    values: number[];
    colors?: string[];
  };
}

const ChartDisplay = ({ chartType, chartData }: ChartDisplayProps) => {
  const chartRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!chartData || !chartRef.current) return;

    const renderChart = () => {
      if (!window.Plotly || !chartRef.current) return;

      let plotData: Record<string, unknown>[];
      let layout: Record<string, unknown>;

      if (chartType === "pie") {
        plotData = [
          {
            type: "pie",
            labels: chartData.labels,
            values: chartData.values,
            marker: {
              colors: chartData.colors || ["#3b82f6", "#10b981", "#f97316", "#dc2626", "#6b7280"],
            },
            textinfo: "label",
            textposition: "outside",
            hovertemplate: "<b>%{label}</b><extra></extra>",
          },
        ];

        layout = {
          title: { text: "", font: { size: 16 } },
          margin: { t: 20, r: 20, b: 20, l: 20 },
          plot_bgcolor: "transparent",
          paper_bgcolor: "transparent",
          showlegend: true,
          legend: { orientation: "h", y: -0.1 },
        };
      } else {
        plotData = [
          {
            type: "bar",
            x: chartData.labels,
            y: chartData.values,
            marker: {
              color:
                chartData.colors ||
                chartData.labels.map((_, idx) => {
                  const colors = ["#dc2626", "#f97316", "#3b82f6"];
                  return colors[idx % colors.length];
                }),
            },
            textposition: "none",
            hovertemplate: "<b>%{x}</b><extra></extra>",
          },
        ];

        layout = {
          title: { text: "", font: { size: 16 } },
          margin: { t: 20, r: 20, b: 40, l: 40 },
          plot_bgcolor: "transparent",
          paper_bgcolor: "transparent",
          xaxis: { showgrid: false },
          yaxis: { showgrid: true, gridcolor: "#e5e7eb" },
        };
      }

      window.Plotly.newPlot(chartRef.current, plotData, layout, {
        responsive: true,
        displayModeBar: false,
        displaylogo: false,
      });
    };

    if (window.Plotly) {
      renderChart();
      return;
    }

    const existingScript = document.querySelector('script[src="https://cdn.plot.ly/plotly-3.1.1.min.js"]');
    if (existingScript) {
      existingScript.addEventListener("load", renderChart);
      return () => {
        existingScript.removeEventListener("load", renderChart);
      };
    }

    const script = document.createElement("script");
    script.src = "https://cdn.plot.ly/plotly-3.1.1.min.js";
    script.async = true;
    script.onload = renderChart;
    document.body.appendChild(script);

    return () => {
      // Cleanup
    };
  }, [chartData, chartType]);

  return <div className="h-[300px] mb-4" ref={chartRef}></div>;
};

export default ChartDisplay;
