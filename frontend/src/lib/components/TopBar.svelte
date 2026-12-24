<script lang="ts">
	import { DropdownMenu } from 'bits-ui';
	import CircleHelp from '@lucide/svelte/icons/circle-question-mark';
	import { FIELD_HELP_STORAGE, useFieldHelp } from '#lib/utils/fieldHelpState.svelte.ts';
	import { startTour } from '#lib/utils/tour.ts';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale, setLocale } from '#lib/paraglide/runtime.js';
	import { LANGUAGES } from '#lib/utils/languages.ts';
	import type { Crumb, CurrentUser, Lang, Ref, Theme } from '#lib/types.ts';
	import Breadcrumbs from './Breadcrumbs.svelte';
	import NotificationBell from './NotificationBell.svelte';

	let {
		title,
		crumbs,
		user,
		theme,
		domains,
		folder: savedFolder = '',
		onmenu
	}: {
		title: string;
		crumbs: Crumb[];
		user: CurrentUser;
		theme: Theme;
		domains: Ref[];
		/** The domain last chosen (cookie), used when the URL names none. */
		folder?: string;
		onmenu: () => void;
	} = $props();

	let chosen = $state<Theme | null>(null);
	const activeTheme = $derived(chosen ?? theme);
	let logoutForm: HTMLFormElement | undefined = $state();
	const folder = $derived(page.url.searchParams.get('folder') ?? savedFolder);
	const themeOptions = $derived<[Theme, string][]>([
		['light', m.theme_light()],
		['dark', m.theme_dark()],
		['system', m.theme_system()]
	]);

	const fieldHelp = useFieldHelp();
	function toggleFieldHelp() {
		fieldHelp.on = !fieldHelp.on;
		localStorage.setItem(FIELD_HELP_STORAGE, fieldHelp.on ? '1' : '0');
		void savePreference({ field_help: fieldHelp.on });
	}

	async function savePreference(prefs: Partial<{ theme: Theme; lang: Lang; field_help: boolean }>) {
		await fetch('/fe-api/iam/current-user/', {
			method: 'PATCH',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ preferences: prefs })
		}).catch(() => undefined);
	}

	function chooseTheme(value: string) {
		const next = value as Theme;
		document.documentElement.classList.remove('light', 'dark', 'system');
		document.documentElement.classList.add(next);
		document.cookie = `theme=${next}; path=/; max-age=31536000; samesite=lax`;
		chosen = next;
		void savePreference({ theme: next });
	}

	async function chooseLang(value: string) {
		await savePreference({ lang: value as Lang });
		setLocale(value as Lang);
	}

	function chooseDomain(event: Event) {
		const value = (event.currentTarget as HTMLSelectElement).value;
		// Remembered for the next visit (§11.1); an empty value clears it.
		document.cookie = value
			? `folder=${encodeURIComponent(value)}; path=/; max-age=31536000; samesite=lax`
			: 'folder=; path=/; max-age=0; samesite=lax';
		const url = new URL(page.url.href);
		if (value) url.searchParams.set('folder', value);
		else url.searchParams.delete('folder');
		url.searchParams.delete('offset');
		void goto(url, { reset: false });
	}
</script>

<!-- Wraps on a narrow screen (release 2: the Field help switch made the row too long at 360 px):
     the title keeps at least 10rem, and the controls move to a second row. -->
<header
	class="flex min-h-14 flex-wrap items-center gap-x-3 gap-y-1 border-b border-border bg-surface px-4 py-1"
>
	<button type="button" class="btn-ghost lg:hidden" aria-label={m.nav_open()} onclick={onmenu}>
		<svg aria-hidden="true" viewBox="0 0 24 24" class="size-5 fill-none stroke-current stroke-2">
			<path d="M4 6h16M4 12h16M4 18h16" />
		</svg>
	</button>

	<div class="flex min-w-40 flex-1 basis-0 flex-col justify-center py-1">
		<!-- A trail of one is the page itself, already the heading below. -->
		<Breadcrumbs items={crumbs.length > 1 ? crumbs : []} />
		<h1 class="truncate text-lg font-semibold text-text">{title}</h1>
	</div>

	{#if domains.length > 1}
		<label class="flex items-center gap-2 text-sm text-text-muted">
			<span class="sr-only md:not-sr-only">{m.domain_switcher()}</span>
			<select class="input h-8 w-32 md:w-44" value={folder} onchange={chooseDomain}>
				<option value="">{m.all_domains()}</option>
				{#each domains as d (d.id)}
					<option value={d.id}>{d.str}</option>
				{/each}
			</select>
		</label>
	{/if}

	<!-- Field Help ON / OFF (release 2, request 3): type badges, formats and checks on every form. -->
	<button
		type="button"
		role="switch"
		aria-checked={fieldHelp.on}
		data-tour="field-help"
		class={[
			'inline-flex h-9 cursor-pointer items-center gap-2 rounded-md border px-2.5 text-sm font-medium transition-colors',
			fieldHelp.on
				? 'border-primary/40 bg-primary-subtle text-primary-hover'
				: 'border-border-input bg-surface text-text-muted hover:text-text'
		]}
		title={m.fh_toggle_hint()}
		onclick={toggleFieldHelp}
	>
		<CircleHelp aria-hidden="true" class="size-4" />
		<span class="hidden sm:inline">{m.fh_toggle()}</span><span class="sr-only sm:hidden">
			{m.fh_toggle()}
		</span>
		<span
			aria-hidden="true"
			class={[
				'rounded-sm px-1 text-[0.6875rem] font-semibold',
				fieldHelp.on ? 'bg-primary text-on-primary' : 'bg-page text-text-muted'
			]}
		>
			{fieldHelp.on ? m.fh_on() : m.fh_off()}
		</span>
	</button>

	<!-- R2-1: notifications (assignments, expired evidence, overdue controls). -->
	<NotificationBell />

	<!-- Theme: its own control in the top bar (§11.1). -->
	<DropdownMenu.Root>
		<DropdownMenu.Trigger
			class="btn-ghost h-9"
			aria-label={m.theme_choose({ theme: themeOptions.find(([v]) => v === activeTheme)?.[1] ?? '' })}
		>
			<svg aria-hidden="true" viewBox="0 0 24 24" class="size-5 fill-none stroke-current stroke-2">
				{#if activeTheme === 'dark'}
					<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8Z" />
				{:else if activeTheme === 'light'}
					<circle cx="12" cy="12" r="4" />
					<path
						d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"
					/>
				{:else}
					<rect x="3" y="4" width="18" height="12" rx="2" />
					<path d="M8 20h8M12 16v4" />
				{/if}
			</svg>
		</DropdownMenu.Trigger>
		<DropdownMenu.Portal>
			<DropdownMenu.Content
				align="end"
				sideOffset={4}
				class="z-50 w-44 rounded-lg border border-border bg-surface p-1 text-sm text-text shadow-raised"
			>
				<DropdownMenu.RadioGroup value={activeTheme} onValueChange={chooseTheme}>
					<DropdownMenu.GroupHeading class="px-3 py-1 text-xs font-semibold text-text-muted">
						{m.theme()}
					</DropdownMenu.GroupHeading>
					{#each themeOptions as [value, label] (value)}
						<DropdownMenu.RadioItem class="menu-item" {value}>
							{#snippet children({ checked })}
								<span class="w-4" aria-hidden="true">{checked ? '✓' : ''}</span>{label}
							{/snippet}
						</DropdownMenu.RadioItem>
					{/each}
				</DropdownMenu.RadioGroup>
			</DropdownMenu.Content>
		</DropdownMenu.Portal>
	</DropdownMenu.Root>

	<DropdownMenu.Root>
		<!-- Named by its own text (the visible name first), so speech input can use what it shows. -->
		<DropdownMenu.Trigger class="btn-ghost h-9 gap-2">
			<span
				aria-hidden="true"
				class="flex size-7 items-center justify-center rounded-full bg-primary-subtle text-xs font-semibold text-primary-hover"
			>
				{(user.first_name[0] ?? user.email[0] ?? '?').toUpperCase()}
			</span>
			<span class="hidden max-w-40 truncate text-sm text-text sm:inline">
				{user.first_name || user.email}
			</span>
			<span class="sr-only">{m.user_menu()}</span>
		</DropdownMenu.Trigger>
		<DropdownMenu.Portal>
			<DropdownMenu.Content
				align="end"
				sideOffset={4}
				class="z-50 w-64 rounded-lg border border-border bg-surface p-1 text-sm text-text shadow-raised"
			>
				<div class="px-3 py-2">
					<p class="font-medium">{`${user.first_name} ${user.last_name}`.trim() || user.email}</p>
					<p class="truncate text-text-muted">{user.email}</p>
				</div>
				<DropdownMenu.Separator class="my-1 h-px bg-border" />
				<DropdownMenu.Item class="menu-item" onSelect={() => goto('/settings')}>
					{m.nav_settings()}
				</DropdownMenu.Item>
				<DropdownMenu.Item class="menu-item" onSelect={() => goto('/settings/preferences')}>
					{m.preferences()}
				</DropdownMenu.Item>
				<DropdownMenu.Item class="menu-item" onSelect={() => goto('/settings/password')}>
					{m.change_password()}
				</DropdownMenu.Item>
				<DropdownMenu.Item class="menu-item" onSelect={() => goto('/settings/tokens')}>
					{m.access_tokens()}
				</DropdownMenu.Item>
				<DropdownMenu.Item class="menu-item" onSelect={() => void startTour(user)}>
					{m.tour_restart()}
				</DropdownMenu.Item>
				<DropdownMenu.Separator class="my-1 h-px bg-border" />
				<DropdownMenu.RadioGroup value={getLocale()} onValueChange={chooseLang}>
					<DropdownMenu.GroupHeading class="px-3 py-1 text-xs font-semibold text-text-muted">
						{m.language()}
					</DropdownMenu.GroupHeading>
					{#each LANGUAGES as lang (lang.value)}
						<DropdownMenu.RadioItem class="menu-item" value={lang.value}>
							{#snippet children({ checked })}
								<span class="w-4" aria-hidden="true">{checked ? '✓' : ''}</span>{lang.label}
							{/snippet}
						</DropdownMenu.RadioItem>
					{/each}
				</DropdownMenu.RadioGroup>
				<DropdownMenu.Separator class="my-1 h-px bg-border" />
				<DropdownMenu.Item class="menu-item" onSelect={() => logoutForm?.requestSubmit()}>
					{m.log_out()}
				</DropdownMenu.Item>
			</DropdownMenu.Content>
		</DropdownMenu.Portal>
	</DropdownMenu.Root>
	<form bind:this={logoutForm} method="POST" action="/logout" class="hidden"></form>
</header>
