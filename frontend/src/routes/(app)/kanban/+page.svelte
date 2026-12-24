<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import { formatDay } from '#lib/utils/format.ts';
	import type { ApiObject, Ref } from '#lib/types.ts';

	/** R2-6: applied controls by status. Drag a card, or pick its status, to move it. */
	let { data, form } = $props();
	// A moved card shows in its new column at once; a refusal puts it back.
	let pending = $state<Record<string, string>>({});
	let moveForm = $state<HTMLFormElement | null>(null);
	let moveId = $state('');
	let moveStatus = $state('');
	let dragging = $state<string | null>(null);
	let over = $state<string | null>(null);

	const statusOf = (card: ApiObject) => pending[String(card.id)] ?? String(card.status);
	const columns = $derived(
		data.statuses.map((s) => ({ ...s, cards: data.cards.filter((c) => statusOf(c) === s.value) }))
	);
	const moveError = $derived(form && 'moveError' in form ? String(form.moveError) : null);

	function move(id: string, status: string) {
		const card = data.cards.find((c) => c.id === id);
		if (!card || statusOf(card) === status) return;
		pending = { ...pending, [id]: status };
		moveId = id;
		moveStatus = status;
		queueMicrotask(() => moveForm?.requestSubmit());
	}

	function owners(card: ApiObject): string {
		return ((card.owner as Ref[] | undefined) ?? []).map((o) => o.str).join(', ');
	}

	function filterCategory(value: string) {
		const url = new URL(page.url.href);
		if (value) url.searchParams.set('category', value);
		else url.searchParams.delete('category');
		void goto(url, { reset: false });
	}
</script>

<form
	method="POST"
	action="?/move"
	class="hidden"
	bind:this={moveForm}
	{@attach fromAction(enhance, () => () => async ({ result, update }) => {
		const id = moveId;
		if (result.type === 'success') toast.success(m.updated());
		await update({ reset: false });
		const { [id]: _done, ...rest } = pending;
		void _done;
		pending = rest; // the reloaded row, or the refusal, now says where it is
	})}
>
	<input type="hidden" name="id" value={moveId} />
	<input type="hidden" name="status" value={moveStatus} />
</form>

<div class="flex flex-col gap-4">
	<div class="flex flex-wrap items-end gap-3">
		<p class="flex-1 text-sm text-text-muted">
			{data.canChange ? m.kanban_hint() : m.kanban_read_only()}
		</p>
		<label class="flex flex-col gap-1 text-sm font-medium text-text">
			{m.f_category()}
			<select class="input" value={data.category} onchange={(e) => filterCategory(e.currentTarget.value)}>
				<option value="">{m.kanban_all_categories()}</option>
				{#each data.categories as option (option.value)}
					<option value={option.value}>{option.label}</option>
				{/each}
			</select>
		</label>
	</div>
	{#if moveError}<ErrorBanner messages={moveError} />{/if}
	{#if data.total > data.limit}
		<p role="status" class="text-sm text-text-muted">
			{m.kanban_capped({ shown: data.limit, total: data.total })}
		</p>
	{/if}

	{#if data.loadError}
		<ErrorBanner messages={data.loadError} onretry={() => goto(page.url.href, { refreshAll: true })} />
	{:else if data.cards.length === 0}
		<div class="card">
			<EmptyState
				title={m.empty_title({ name: m.model_appliedcontrol_plural().toLowerCase() })}
				body={m.kanban_empty()}
			/>
		</div>
	{:else}
		<div class="flex gap-4 overflow-x-auto pb-2">
			{#each columns as column (column.value)}
				<section
					aria-labelledby="col-{column.value}"
					class="flex w-72 shrink-0 flex-col rounded-lg border border-border bg-page {over === column.value
						? 'ring-2 ring-primary'
						: ''}"
					ondragover={(e) => {
						if (!dragging) return;
						e.preventDefault();
						over = column.value;
					}}
					ondragleave={() => (over = over === column.value ? null : over)}
					ondrop={(e) => {
						e.preventDefault();
						over = null;
						if (dragging) move(dragging, column.value);
						dragging = null;
					}}
				>
					<h2
						id="col-{column.value}"
						class="flex items-center justify-between px-3 py-2 text-sm font-semibold text-text"
					>
						{column.label}
						<span class="text-text-muted">{column.cards.length}</span>
					</h2>
					<ul class="flex min-h-16 flex-col gap-2 px-2 pb-2">
						{#each column.cards as card (card.id)}
							<li
								class="card p-3 {dragging === card.id ? 'opacity-50' : ''} {data.canChange
									? 'cursor-grab'
									: ''}"
								draggable={data.canChange}
								ondragstart={(e) => {
									dragging = String(card.id);
									e.dataTransfer?.setData('text/plain', String(card.id));
								}}
								ondragend={() => (dragging = null)}
							>
								<a class="link text-sm font-medium" href="/applied-controls/{card.id}">
									{#if card.ref_id}<span class="text-text-muted">{card.ref_id}</span>{/if}
									{card.name}
								</a>
								<dl class="mt-1 text-xs text-text-muted">
									{#if card.eta}
										<div class={card.is_overdue ? 'font-medium text-danger-text' : ''}>
											<dt class="inline">{m.f_eta()}:</dt>
											<dd class="inline">
												{formatDay(card.eta)}{#if card.is_overdue}
													· {m.overdue_marker()}{/if}
											</dd>
										</div>
									{/if}
									{#if owners(card)}
										<div>
											<dt class="inline">{m.f_owner()}:</dt>
											<dd class="inline">{owners(card)}</dd>
										</div>
									{/if}
								</dl>
								{#if data.canChange}
									<label class="sr-only" for="status-{card.id}">
										{m.kanban_status_for({ name: String(card.name) })}
									</label>
									<select
										id="status-{card.id}"
										class="input mt-2 h-8 text-xs"
										value={statusOf(card)}
										onchange={(e) => move(String(card.id), e.currentTarget.value)}
									>
										{#each data.statuses as option (option.value)}
											<option value={option.value}>{option.label}</option>
										{/each}
									</select>
								{/if}
							</li>
						{/each}
					</ul>
				</section>
			{/each}
		</div>
	{/if}
</div>
