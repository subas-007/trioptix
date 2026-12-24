<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import { formatDate } from '#lib/utils/format.ts';

	let { data, form } = $props();
	const hasUnread = $derived(data.notes.some((n) => !n.read_at));
	const filters = $derived([
		{ href: '/notifications', label: m.nt_all(), current: !data.unread },
		{ href: '/notifications?unread=true', label: m.nt_unread_only(), current: data.unread }
	]);
	const markAll = () => () => {
		return async ({ result, update }: { result: { type: string }; update: () => Promise<void> }) => {
			await update();
			if (result.type === 'success') toast.success(m.nt_marked_all());
		};
	};
</script>

<section class="card max-w-4xl">
	<div class="flex flex-wrap items-center justify-between gap-3 border-b border-border px-4 py-3">
		<nav aria-label={m.nt_title()} class="flex gap-1">
			{#each filters as f (f.href)}
				<a
					href={f.href}
					aria-current={f.current ? 'page' : undefined}
					class={['btn-ghost h-8', f.current && 'bg-primary-subtle text-primary-hover']}
				>
					{f.label}
				</a>
			{/each}
		</nav>
		{#if hasUnread}
			<form method="POST" action="?/readAll" {@attach fromAction(enhance, markAll)}>
				<button type="submit" class="btn-secondary h-8">{m.nt_mark_all()}</button>
			</form>
		{/if}
	</div>

	{#if form?.error}<div class="p-4"><ErrorBanner messages={form.error} /></div>{/if}
	{#if data.loadError}
		<div class="p-4">
			<ErrorBanner messages={data.loadError} onretry={() => goto(page.url.href, { refreshAll: true })} />
		</div>
	{:else if data.notes.length === 0}
		<EmptyState title={m.nt_empty_title()} body={m.nt_empty_body()} />
	{:else}
		<ul>
			{#each data.notes as note (note.id)}
				<li class="flex flex-wrap items-start gap-3 border-b border-border px-4 py-3 last:border-0">
					<span
						aria-hidden="true"
						class={['mt-1.5 size-2 shrink-0 rounded-full', note.read_at ? 'bg-transparent' : 'bg-primary']}
					></span>
					<div class="min-w-0 flex-1">
						<p class={['text-sm', note.read_at ? 'text-text' : 'font-semibold text-text']}>
							{#if !note.read_at}<span class="sr-only">{m.nt_unread()}:</span>{/if}
							{note.title}
						</p>
						{#if note.body}<p class="mt-0.5 text-sm whitespace-pre-line text-text-muted">{note.body}</p>{/if}
						<p class="mt-1 text-xs text-text-muted">{formatDate(note.created_at)}</p>
					</div>
					<div class="flex gap-2">
						{#if !note.read_at}
							<form method="POST" action="?/read" {@attach fromAction(enhance)}>
								<input type="hidden" name="id" value={note.id} />
								<button type="submit" class="btn-ghost h-8" aria-label="{m.nt_mark_read()}: {note.title}">
									{m.nt_mark_read()}
								</button>
							</form>
						{/if}
						{#if note.link}
							<form method="POST" action="?/open" {@attach fromAction(enhance)}>
								<input type="hidden" name="id" value={note.id} />
								<button type="submit" class="btn-secondary h-8" aria-label="{m.nt_open()}: {note.title}">
									{m.nt_open()}
								</button>
							</form>
						{/if}
					</div>
				</li>
			{/each}
		</ul>
	{/if}
</section>
