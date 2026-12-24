<script lang="ts">
	import { onMount } from 'svelte';
	import type { EChartsOption } from 'echarts';
	import type { ECharts } from 'echarts/core';
	import { loadECharts } from '#lib/utils/echarts.ts';
	import { readTokens, type ChartTokens } from '#lib/utils/executive.ts';

	/**
	 * One ECharts chart (release 2, request 7). The option is built from the theme's chart tokens and
	 * built again when the scheme changes, so light and dark each get their own validated steps. The
	 * picture is named for assistive technology by `label`; the numbers behind it are the panel's
	 * table view (ChartPanel).
	 */
	let {
		option,
		label,
		height = 256
	}: { option: (tokens: ChartTokens) => EChartsOption; label: string; height?: number } = $props();

	let el: HTMLDivElement;
	let chart: ECharts | undefined = $state();
	let scheme = $state(0);

	onMount(() => {
		let disposed = false;
		const resize = new ResizeObserver(() => chart?.resize());
		const themeChanged = () => (scheme += 1);
		const classes = new MutationObserver(themeChanged);
		const media = matchMedia('(prefers-color-scheme: dark)');
		void loadECharts().then((echarts) => {
			if (disposed) return;
			chart = echarts.init(el, undefined, { renderer: 'svg' });
			resize.observe(el);
			classes.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });
			media.addEventListener('change', themeChanged);
		});
		return () => {
			disposed = true;
			resize.disconnect();
			classes.disconnect();
			media.removeEventListener('change', themeChanged);
			chart?.dispose();
		};
	});

	$effect(() => {
		void scheme;
		if (chart) chart.setOption(option(readTokens(el)), { notMerge: true });
	});
</script>

<div bind:this={el} role="img" aria-label={label} class="w-full" style:height="{height}px"></div>
