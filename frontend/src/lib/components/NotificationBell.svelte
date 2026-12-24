<script lang="ts">
	import { DropdownMenu } from 'bits-ui';
	import Bell from '@lucide/svelte/icons/bell';
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { m } from '#lib/paraglide/messages.js';
	import { formatDate } from '#lib/utils/format.ts';

	/** R2-1: the top bar's notification bell, with the unread count and the latest few. */
	interface Note {
		id: string;
		title: string;
		body: string;
		link: string;
		read_at: string | null;
		created_at: string;
	}

	const POLL_MS = 60_000;
	let unread = $state(0);
	let notes = $state<Note[]>([]);
	let loading = $state(false);

	async function refreshCount() {
		const res = await fetch('/fe-api/notifications/status/').catch(() => null);
		if (res?.ok) unread = ((await res.json()) as { unread: number }).unread;
	}

	async function loadLatest() {
		loading = true;
		const res = await fetch('/fe-api/notifications/?limit=8').catch(() => null);
		loading = false;
		if (!res?.ok) return;
		const body = (await res.json()) as { results?: Note[] } | Note[];
		notes = Array.isArray(body) ? body : (body.results ?? []);
	}

	async function post(path: string) {
		await fetch(`/fe-api/notifications/${path}`, { method: 'POST' }).catch(() => undefined);
	}

	async function open(note: Note) {
		if (!note.read_at) {
			await post(`${note.id}/read/`);
			unread = Math.max(0, unread - 1);
		}
		if (note.link) await goto(note.link);
	}

	async function markAll() {
		await post('read-all/');
		unread = 0;
		notes = notes.map((n) => ({ ...n, read_at: n.read_at ?? new Date().toISOString() }));
	}

	onMount(() => {
		void refreshCount();
		const timer = setInterval(() => void refreshCount(), POLL_MS);
		return () => clearInterval(timer);
	});
</script>

<DropdownMenu.Root
	onOpenChange={(isOpen) => {
		if (isOpen) void loadLatest();
	}}
>
	<DropdownMenu.Trigger
		class="btn-ghost relative h-9"
		aria-label={unread ? m.nt_bell_unread({ count: unread }) : m.nt_bell()}
	>
		<Bell aria-hidden="true" class="size-5" />
		{#if unread}
			<span
				aria-hidden="true"
				class="absolute top-1 right-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-danger px-1 text-[0.625rem] leading-none font-semibold text-on-danger"
			>
				{unread > 99 ? '99+' : unread}
			</span>
		{/if}
	</DropdownMenu.Trigger>
	<DropdownMenu.Portal>
		<DropdownMenu.Content
			align="end"
			sideOffset={4}
			class="z-50 w-80 rounded-lg border border-border bg-surface p-1 text-sm text-text shadow-raised"
		>
			<DropdownMenu.Group>
				<DropdownMenu.GroupHeading class="px-3 py-1 text-xs font-semibold text-text-muted">
					{m.nt_title()}
				</DropdownMenu.GroupHeading>
				{#if loading && notes.length === 0}
					<p class="px-3 py-2 text-text-muted">{m.loading()}</p>
				{:else if notes.length === 0}
					<p class="px-3 py-2 text-text-muted">{m.nt_empty_title()}</p>
				{:else}
					{#each notes as note (note.id)}
						<DropdownMenu.Item class="menu-item items-start gap-2" onSelect={() => void open(note)}>
							<span
								aria-hidden="true"
								class={[
									'mt-1.5 size-2 shrink-0 rounded-full',
									note.read_at ? 'bg-transparent' : 'bg-primary'
								]}
							></span>
							<span class="flex min-w-0 flex-col">
								<span class={['truncate', note.read_at ? 'text-text-muted' : 'font-medium']}>
									{#if !note.read_at}<span class="sr-only">{m.nt_unread()}:</span>{/if}
									{note.title}
								</span>
								<span class="text-xs text-text-muted">{formatDate(note.created_at)}</span>
							</span>
						</DropdownMenu.Item>
					{/each}
				{/if}
			</DropdownMenu.Group>
			<DropdownMenu.Separator class="my-1 h-px bg-border" />
			{#if unread}
				<DropdownMenu.Item class="menu-item" onSelect={() => void markAll()}>
					{m.nt_mark_all()}
				</DropdownMenu.Item>
			{/if}
			<DropdownMenu.Item class="menu-item" onSelect={() => goto('/notifications')}>
				{m.nt_view_all()}
			</DropdownMenu.Item>
		</DropdownMenu.Content>
	</DropdownMenu.Portal>
</DropdownMenu.Root>
