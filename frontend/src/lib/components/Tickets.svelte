<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import RefreshCw from '@lucide/svelte/icons/refresh-cw';
	import { enhance } from '$app/forms';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import StatusBadge from '#lib/components/StatusBadge.svelte';
	import Select from '#lib/components/fields/Select.svelte';
	import TextArea from '#lib/components/fields/TextArea.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';
	import type { ApiObject, Choice } from '#lib/types.ts';
	import { formatDate } from '#lib/utils/format.ts';

	/**
	 * R3-4: tickets in Jira or ServiceNow for a control, a finding or an incident. One is opened
	 * here; its status is read every 15 minutes, or now with Refresh.
	 */
	let {
		tickets,
		failed = false,
		canOpen,
		connections,
		defaultSummary = '',
		form
	}: {
		tickets: ApiObject[];
		failed?: boolean;
		canOpen: boolean;
		connections: Choice[];
		defaultSummary?: string;
		form: Record<string, unknown> | null | undefined;
	} = $props();

	let busy = $state(false);
	let refreshing = $state<string | null>(null);
	const errors = $derived((form?.ticketErrors ?? {}) as Record<string, string[] | undefined>);
</script>

<section aria-labelledby="tickets-heading" class="card">
	<div class="border-b border-border px-4 py-3">
		<h2 id="tickets-heading" class="text-base font-semibold text-text">{m.tk_title()}</h2>
		<p class="mt-1 text-sm text-text-muted">{m.tk_hint()}</p>
	</div>

	{#if canOpen && connections.length}
		<form
			method="POST"
			action="?/openTicket"
			class="grid grid-cols-1 gap-4 border-b border-border p-4 sm:grid-cols-2"
			{@attach fromAction(enhance, () => () => {
				busy = true;
				return async ({ result, update }) => {
					busy = false;
					if (result.type === 'success')
						toast.success(m.tk_opened({ key: String(result.data?.ticketOpened ?? '') }));
					await update({ reset: result.type === 'success' });
				};
			})}
		>
			{#if form?.ticketError}<div class="sm:col-span-2">
					<ErrorBanner messages={String(form.ticketError)} />
				</div>{/if}
			<Select
				name="connection"
				label={m.tk_connection()}
				required
				options={connections}
				value={connections[0]?.value ?? ''}
				errors={errors.connection}
			/>
			<TextField
				name="summary"
				label={m.tk_summary()}
				maxlength={255}
				value={defaultSummary}
				errors={errors.summary}
			/>
			<div class="sm:col-span-2">
				<TextArea
					name="description"
					label={m.f_description()}
					hint={m.tk_description_hint()}
					maxlength={20000}
					rows={3}
					errors={errors.description}
				/>
			</div>
			<div class="flex justify-end sm:col-span-2">
				<button type="submit" class="btn-primary" disabled={busy}>
					{busy ? m.tk_opening() : m.tk_open()}
				</button>
			</div>
		</form>
	{:else if canOpen}
		<p class="border-b border-border p-4 text-sm text-text-muted">{m.tk_no_connection()}</p>
	{/if}

	{#if failed}
		<div class="p-4"><ErrorBanner messages={m.load_failed()} /></div>
	{:else if tickets.length === 0}
		<EmptyState title={m.tk_empty()} body={m.tk_hint()} />
	{:else}
		<div class="relative overflow-x-auto">
			<table class="w-full text-left text-sm">
				<thead class="border-b border-border bg-page text-text-muted">
					<tr>
						<th scope="col" class="h-10 px-4 font-medium">{m.tk_key()}</th>
						<th scope="col" class="h-10 px-4 font-medium">{m.tk_summary()}</th>
						<th scope="col" class="h-10 px-4 font-medium">{m.f_status()}</th>
						<th scope="col" class="h-10 px-4 font-medium">{m.tk_last_read()}</th>
						<th scope="col" class="h-10 px-4 text-right font-medium">
							<span class="sr-only">{m.actions()}</span>
						</th>
					</tr>
				</thead>
				<tbody>
					{#each tickets as row (row.id)}
						<tr class="border-b border-border align-top last:border-0">
							<td class="px-4 py-3 whitespace-nowrap">
								{#if row.url}
									<a class="link" href={String(row.url)} target="_blank" rel="noopener noreferrer">
										{row.key}
									</a>
								{:else}{row.key}{/if}
							</td>
							<td class="px-4 py-3 text-text">{row.summary}</td>
							<td class="px-4 py-3 text-text">
								{#if row.status}
									<StatusBadge value={row.is_done ? 'done' : 'in_progress'} label={String(row.status)} />
								{:else}—{/if}
								{#if row.last_error}
									<p class="mt-1 text-xs text-danger-text">{row.last_error}</p>
								{/if}
							</td>
							<td class="px-4 py-3 whitespace-nowrap text-text">
								{formatDate(row.last_synced_at as string | null)}
							</td>
							<td class="px-4 py-2 text-right">
								<form
									method="POST"
									action="?/refreshTicket"
									{@attach fromAction(enhance, () => () => {
										refreshing = String(row.id);
										return async ({ update }) => {
											await update();
											refreshing = null;
										};
									})}
								>
									<input type="hidden" name="ticket" value={row.id} />
									<button
										type="submit"
										class="btn-ghost h-8"
										disabled={refreshing === row.id}
										aria-label={m.tk_refresh_one({ key: String(row.key) })}
										title={m.tk_refresh_one({ key: String(row.key) })}
									>
										<RefreshCw
											aria-hidden="true"
											class={['size-4', refreshing === row.id && 'animate-spin']}
										/>
									</button>
								</form>
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
	{/if}
</section>
