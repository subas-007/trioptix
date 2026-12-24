<script lang="ts">
	import { Dialog } from 'bits-ui';
	import { onMount, untrack } from 'svelte';
	import { afterNavigate } from '$app/navigation';
	import { page } from '$app/state';
	import { m } from '#lib/paraglide/messages.js';
	import SideBar from '#lib/components/SideBar/SideBar.svelte';
	import TopBar from '#lib/components/TopBar.svelte';
	import {
		formatGroupState,
		groupOpen,
		visibleFooter,
		visibleNav,
		type GroupState
	} from '#lib/utils/navData.ts';
	import type { Crumb } from '#lib/types.ts';
	import { FIELD_HELP_STORAGE, FieldHelpState, provideFieldHelp } from '#lib/utils/fieldHelpState.svelte.ts';
	import { shouldAutoStart, startTour } from '#lib/utils/tour.ts';

	let { data, children } = $props();
	let drawerOpen = $state(false);
	// Seeded from the cookies the server read, so the first paint already has the user's menu.
	// Read once: after that the toggles own the state (and write the cookies).
	let mini = $state(untrack(() => data.nav.mini));
	let groupState = $state<GroupState>(untrack(() => data.nav.groups));
	// Field Help (release 2, request 3): on for new users until they turn it off.
	const fieldHelp = provideFieldHelp(
		new FieldHelpState(untrack(() => data.user.preferences.field_help ?? true))
	);
	$effect(() => {
		// A choice made before the preference existed on the server (this browser only) still counts.
		if (data.user.preferences.field_help !== undefined) return;
		const local = localStorage.getItem(FIELD_HELP_STORAGE);
		if (local === '0' || local === '1') fieldHelp.on = local === '1';
	});
	const remember = (name: string, value: string) =>
		(document.cookie = `${name}=${value}; path=/; max-age=31536000; samesite=lax`);

	function toggleMini() {
		mini = !mini;
		remember('nav_mini', mini ? '1' : '0');
	}

	function toggleGroup(id: string) {
		const group = groups.find((g) => g.id === id);
		if (!group) return;
		groupState = { ...groupState, [id]: !groupOpen(group, groupState, page.url.pathname) };
		remember('nav_open', formatGroupState(groupState));
	}

	const groups = $derived(visibleNav(data.user, data.flags));
	const footer = $derived(visibleFooter(data.user));
	const title = $derived(String(page.data.title ?? m.product_name()));
	const crumbs = $derived((page.data.crumbs as Crumb[] | undefined) ?? []);

	afterNavigate(() => (drawerOpen = false));

	// The product tour (release 2, request 5): once, on the first sign-in, after the page has settled.
	onMount(() => {
		if (!shouldAutoStart(data.user, localStorage)) return;
		const timer = setTimeout(() => void startTour(data.user), 600);
		return () => clearTimeout(timer);
	});
</script>

<svelte:head><title>{title} · {m.product_name()}</title></svelte:head>

<a
	href="#content"
	class="sr-only z-50 rounded-md bg-surface px-4 py-2 text-primary focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
>
	{m.skip_to_content()}
</a>

<div class="flex min-h-screen bg-page">
	<!-- ≥ 1024 px: fixed sidebar. Below: the same sidebar in a drawer (§11.4). -->
	<aside
		class={[
			'sticky top-0 hidden h-screen shrink-0 border-r border-border transition-[width] lg:block',
			mini ? 'w-16' : 'w-60'
		]}
	>
		<SideBar
			{groups}
			{footer}
			{mini}
			{groupState}
			pathname={page.url.pathname}
			onmini={toggleMini}
			ongroup={toggleGroup}
		/>
	</aside>

	<Dialog.Root bind:open={drawerOpen}>
		<Dialog.Portal>
			<Dialog.Overlay class="fixed inset-0 z-40 bg-scrim lg:hidden" />
			<Dialog.Content
				class="fixed inset-y-0 left-0 z-50 w-72 max-w-[85vw] border-r border-border shadow-xl lg:hidden"
			>
				<Dialog.Title class="sr-only">{m.nav_main()}</Dialog.Title>
				<Dialog.Close class="btn-ghost absolute top-3 right-3 z-10 h-8" aria-label={m.nav_close()}>
					<svg aria-hidden="true" viewBox="0 0 24 24" class="size-4 fill-none stroke-current stroke-2">
						<path d="M6 6l12 12M18 6 6 18" />
					</svg>
				</Dialog.Close>
				<SideBar
					{groups}
					{footer}
					{groupState}
					pathname={page.url.pathname}
					idPrefix="drawer"
					ongroup={toggleGroup}
				/>
			</Dialog.Content>
		</Dialog.Portal>
	</Dialog.Root>

	<div class="flex min-w-0 flex-1 flex-col">
		<TopBar
			{title}
			{crumbs}
			user={data.user}
			theme={data.theme}
			domains={data.domains}
			folder={data.folder}
			onmenu={() => (drawerOpen = true)}
		/>
		<main id="content" tabindex="-1" class="flex-1 p-4 outline-none lg:p-6">
			{@render children()}
		</main>
	</div>
</div>
