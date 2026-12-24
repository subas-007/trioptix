<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { m } from '#lib/paraglide/messages.js';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import DeleteConfirmModal from '#lib/components/Modals/DeleteConfirmModal.svelte';
	import NumberField from '#lib/components/fields/NumberField.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';
	import { formatDate } from '#lib/utils/format.ts';
	import { FEEDS, powerQuery } from '#lib/utils/metrics.ts';

	let { data, form } = $props();
	const origin = $derived(page.url.origin);
	const FEED_LABEL: Record<(typeof FEEDS)[number], () => string> = {
		audits: () => m.model_complianceassessment_plural(),
		'requirement-results': () => m.feeds_requirement_results(),
		'applied-controls': () => m.model_appliedcontrol_plural(),
		'risk-scenarios': () => m.model_riskscenario_plural(),
		vendors: () => m.model_vendor_plural(),
		'metric-history': () => m.feeds_metric_history()
	};
	let creating = $state(false);
	let copied = $state(false);
	let revoking = $state<{ id: string; name: string } | null>(null);
	let revokeOpen = $state(false);
	const errors = $derived(
		(form && 'errors' in form ? form.errors : {}) as Record<string, string[] | undefined>
	);

	async function copy(secret: string) {
		await navigator.clipboard.writeText(secret);
		copied = true;
	}
</script>

<div class="flex max-w-4xl flex-col gap-6">
	{#if form && 'secret' in form && form.secret}
		<section role="status" class="card border-primary p-5">
			<h2 class="text-base font-semibold text-text">{form.secretName}</h2>
			<p class="mt-1 text-sm text-text-muted">{m.token_created()}</p>
			<div class="mt-3 flex gap-2">
				<input class="input font-mono" readonly value={form.secret} aria-label={m.token_secret()} />
				<button type="button" class="btn-secondary" onclick={() => copy(String(form.secret))}>
					{copied ? m.copied() : m.copy()}
				</button>
			</div>
		</section>
	{/if}

	<section aria-labelledby="new-token" class="card p-6">
		<h2 id="new-token" class="text-base font-semibold text-text">{m.token_new()}</h2>
		<p class="mt-1 mb-4 text-sm text-text-muted">{m.tokens_hint()}</p>
		<form
			method="POST"
			action="?/create"
			class="grid grid-cols-1 items-start gap-4 sm:grid-cols-[1fr_12rem_auto]"
			{@attach fromAction(enhance, () => () => {
				creating = true;
				copied = false;
				return async ({ update }) => {
					creating = false;
					await update();
				};
			})}
		>
			{#if form && 'error' in form && form.error}<div class="sm:col-span-3">
					<ErrorBanner messages={String(form.error)} />
				</div>{/if}
			<TextField
				name="name"
				label={m.token_name()}
				required
				maxlength={100}
				value={form && 'values' in form ? form.values?.name : ''}
				errors={errors.name}
			/>
			<NumberField
				name="expiry_days"
				label={m.token_days()}
				required
				min={1}
				max={365}
				value={Number(form && 'values' in form ? (form.values?.expiry_days ?? 30) : 30)}
				errors={errors.expiry_days}
			/>
			<button type="submit" class="btn-primary sm:mt-6" disabled={creating}>
				{creating ? m.saving() : m.token_new()}
			</button>
		</form>
	</section>

	<section aria-labelledby="token-list" class="card">
		<h2 id="token-list" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
			{m.tokens_title()}
		</h2>
		{#if data.loadError}
			<div class="p-4">
				<ErrorBanner messages={data.loadError} onretry={() => goto(page.url.href, { refreshAll: true })} />
			</div>
		{:else if data.tokens.length === 0}
			<EmptyState title={m.empty_title({ name: m.tokens_title().toLowerCase() })} body={m.tokens_hint()} />
		{:else}
			<div class="relative overflow-x-auto">
				<table class="w-full text-left text-sm">
					<thead class="border-b border-border bg-page text-text-muted">
						<tr>
							<th scope="col" class="h-10 px-4 font-medium">{m.token_name()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.f_created_at()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.token_expires()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.token_last_used()}</th>
							<th scope="col" class="h-10 px-4 text-right font-medium">
								<span class="sr-only">{m.actions()}</span>
							</th>
						</tr>
					</thead>
					<tbody>
						{#each data.tokens as token (token.id)}
							<tr class="border-b border-border last:border-0">
								<td class="h-11 px-4 text-text">{token.name}</td>
								<td class="h-11 px-4 text-text">{formatDate(token.created_at)}</td>
								<td class="h-11 px-4 text-text">{formatDate(token.expiry)}</td>
								<td class="h-11 px-4 text-text">{formatDate(token.last_used_at)}</td>
								<td class="h-11 px-4 text-right">
									<button
										type="button"
										class="btn-ghost h-8 text-danger-text hover:text-danger-text"
										aria-label="{m.token_revoke()} {token.name}"
										onclick={() => {
											revoking = { id: token.id, name: token.name };
											revokeOpen = true;
										}}
									>
										{m.token_revoke()}
									</button>
								</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		{/if}
	</section>

	<!-- R3-5: the read-only feeds a reporting tool reads with one of these tokens. -->
	<section aria-labelledby="feeds-heading" class="card">
		<div class="border-b border-border px-4 py-3">
			<h2 id="feeds-heading" class="text-base font-semibold text-text">{m.feeds_title()}</h2>
			<p class="mt-1 text-sm text-text-muted">{m.feeds_hint()}</p>
		</div>
		<div class="relative overflow-x-auto">
			<table class="w-full text-left text-sm">
				<thead class="border-b border-border bg-page text-text-muted">
					<tr>
						<th scope="col" class="h-10 px-4 font-medium">{m.feeds_dataset()}</th>
						<th scope="col" class="h-10 px-4 font-medium">JSON</th>
						<th scope="col" class="h-10 px-4 font-medium">CSV</th>
					</tr>
				</thead>
				<tbody>
					{#each FEEDS as feed (feed)}
						<tr class="border-b border-border last:border-0">
							<td class="h-11 px-4 text-text">{FEED_LABEL[feed]()}</td>
							<td class="h-11 px-4 font-mono text-xs text-text">{origin}/api/feeds/{feed}/</td>
							<td class="h-11 px-4 font-mono text-xs text-text">{origin}/api/feeds/{feed}/csv/</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
		<div class="flex flex-col gap-2 border-t border-border p-4">
			<h3 class="text-sm font-semibold text-text">{m.feeds_power_bi()}</h3>
			<ol class="list-decimal pl-5 text-sm text-text">
				<li>{m.feeds_step_token()}</li>
				<li>{m.feeds_step_parameter()}</li>
				<li>{m.feeds_step_query()}</li>
			</ol>
			<pre
				class="overflow-x-auto rounded-md border border-border bg-page p-3 font-mono text-xs text-text"
				data-testid="power-query">{powerQuery(origin, 'applied-controls')}</pre>
			<p class="hint">{m.feeds_scope()}</p>
		</div>
	</section>
</div>

{#if revoking}
	<DeleteConfirmModal
		bind:open={revokeOpen}
		endpoint="iam/auth-tokens"
		id={revoking.id}
		name={revoking.name}
		action="?/revoke"
		withCascade={false}
		title={m.token_revoke_title({ name: revoking.name })}
		body={m.token_revoke_body()}
		confirmLabel={m.token_revoke()}
		doneText={m.token_revoked()}
	/>
{/if}
