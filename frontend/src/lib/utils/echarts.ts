/**
 * ECharts (Apache-2.0), loaded on first use and only the parts the dashboard draws, with the SVG
 * renderer: crisp at any zoom, printable, and nothing on the server render.
 */
let loading: Promise<typeof import('echarts/core')> | undefined;

export function loadECharts(): Promise<typeof import('echarts/core')> {
	loading ??= Promise.all([
		import('echarts/core'),
		import('echarts/charts'),
		import('echarts/components'),
		import('echarts/renderers')
	]).then(([core, charts, components, renderers]) => {
		core.use([
			charts.LineChart,
			charts.BarChart,
			charts.PieChart,
			components.GridComponent,
			components.TooltipComponent,
			components.LegendComponent,
			components.TitleComponent,
			renderers.SVGRenderer
		]);
		return core;
	});
	return loading;
}
