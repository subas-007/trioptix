<script lang="ts">
	import type { Snippet } from 'svelte';
	import { tick, untrack } from 'svelte';
	import { closeDrawer, drawers } from '#lib/utils/drawers.svelte.ts';

	/**
	 * An inline creation form (release 2, request 1): it opens downward inside the view and pushes
	 * what follows down; it never overlays the page. One per view is open (drawers.active).
	 * Closing unmounts the content once the motion ends, so a reopened form starts empty.
	 */
	let {
		id,
		title,
		description,
		framed = false,
		class: klass = '',
		children
	}: {
		/** Unique in the view; the trigger points at it with aria-controls. */
		id: string;
		title: string;
		description?: string;
		/** Standing on its own between cards (not inside one): drawn as a card. */
		framed?: boolean;
		/** Classes for the outer box, e.g. a margin above it. */
		class?: string;
		children: Snippet<[{ close: () => void }]>;
	} = $props();

	const open = $derived(drawers.active === id);
	// Mounted while open and during the closing motion.
	let mounted = $state(false);
	// The grid row is 0fr → 1fr one frame after mounting, so the motion runs.
	let expanded = $state(false);
	let region: HTMLElement | undefined = $state();
	let opener: Element | null = null;
	let generation = $state(0);

	// P1-4: the motion's end event can be lost (a busy browser, a cancelled transition): unmount
	// after the motion's length anyway, so a closed drawer never stays in the page.
	const MOTION_MS = 300;
	let fallback: ReturnType<typeof setTimeout> | undefined;

	$effect(() => () => clearTimeout(fallback));

	function reducedMotion(): boolean {
		return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
	}

	$effect(() => {
		const wanted = open;
		untrack(() => {
			if (wanted) void show();
			else if (mounted) hide();
		});
	});

	async function show() {
		clearTimeout(fallback);
		opener = document.activeElement;
		generation += 1;
		mounted = true;
		await tick();
		requestAnimationFrame(async () => {
			expanded = true;
			// The region stops being inert only once the DOM is updated; focus after that.
			await tick();
			bringIntoView();
			region
				?.querySelector<HTMLElement>('input:not([type=hidden]):not([disabled]), select, textarea')
				?.focus({ preventScroll: true });
		});
	}

	function hide() {
		expanded = false;
		clearTimeout(fallback);
		if (reducedMotion()) finish();
		else fallback = setTimeout(finish, MOTION_MS + 100);
	}

	function finish() {
		clearTimeout(fallback);
		if (expanded || !mounted) return;
		mounted = false;
		if (opener instanceof HTMLElement && opener.isConnected) opener.focus({ preventScroll: true });
		opener = null;
	}

	/** Scroll only as much as needed for the top of the form to sit clearly in view. */
	function bringIntoView() {
		if (!region) return;
		const top = region.getBoundingClientRect().top;
		const margin = 16;
		if (top < margin || top > window.innerHeight * 0.6) {
			window.scrollBy({ top: top - margin - 56, behavior: reducedMotion() ? 'auto' : 'smooth' });
		}
	}

	const close = () => closeDrawer(id);

	function onkeydown(event: KeyboardEvent) {
		if (event.key === 'Escape' && !event.defaultPrevented) {
			event.stopPropagation();
			close();
		}
	}
</script>

{#if mounted}
	<div
		class={[
			'grid transition-[grid-template-rows,opacity] duration-300 ease-out motion-reduce:transition-none',
			klass,
			expanded ? 'grid-rows-[1fr] opacity-100' : 'grid-rows-[0fr] opacity-0'
		]}
		ontransitionend={(e) =>
			e.target === e.currentTarget && e.propertyName === 'grid-template-rows' && finish()}
		ontransitioncancel={(e) =>
			e.target === e.currentTarget && e.propertyName === 'grid-template-rows' && finish()}
	>
		<!-- overflow-clip (not hidden) keeps the sticky action bar working inside. -->
		<div class="min-h-0 overflow-clip">
			<!-- Esc anywhere in the form cancels it, as it would close a dialog. -->
			<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
			<section
				{id}
				data-drawer
				bind:this={region}
				aria-labelledby="{id}-title"
				class={[
					'scroll-mt-20 px-4 pt-4 sm:px-6',
					framed ? 'card border-primary/40' : 'border-b border-border bg-page/60'
				]}
				inert={!expanded}
				{onkeydown}
			>
				<h2 id="{id}-title" class="text-base font-semibold text-text">{title}</h2>
				{#if description}<p class="hint mt-1">{description}</p>{/if}
				<div class="mt-4">
					{#key generation}{@render children({ close })}{/key}
				</div>
			</section>
		</div>
	</div>
{/if}
