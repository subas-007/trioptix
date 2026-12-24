<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import DeleteConfirmModal from '#lib/components/Modals/DeleteConfirmModal.svelte';
	import Checkbox from '#lib/components/fields/Checkbox.svelte';
	import TextField from '#lib/components/fields/TextField.svelte';

	let { data, form } = $props();
	let creating = $state(false);
	let copied = $state(false);
	let deleting = $state<{ id: string; name: string } | null>(null);
	let deleteOpen = $state(false);
	const errors = $derived(
		(form && 'errors' in form ? form.errors : {}) as Record<string, string[] | undefined>
	);
	const values = $derived(form && 'values' in form ? form.values : undefined);
	const label = $derived(new Map(data.events.map((e) => [e.value, e.label])));

	async function copy(secret: string) {
		await navigator.clipboard.writeText(secret);
		copied = true;
	}

	/** Send test answers on the page with a toast: delivered, or why not. */
	const ping = () => () => {
		return async ({
			result,
			update
		}: {
			result: { type: string; data?: Record<string, unknown> };
			update: () => Promise<void>;
		}) => {
			await update();
			const p = result.data?.ping as { ok: boolean; status: number | null; error: string } | undefined;
			if (!p) return;
			if (p.ok) toast.success(m.wh_test_ok({ status: String(p.status ?? '') }));
			else toast.error(m.wh_test_failed({ error: p.error }));
		};
	};
</script>

<div class="flex max-w-5xl flex-col gap-6">
	{#if form && 'secret' in form && form.secret}
		<section role="status" class="card border-primary p-5">
			<h2 class="text-base font-semibold text-text">{form.secretName}</h2>
			<p class="mt-1 text-sm text-text-muted">{m.wh_created()}</p>
			<div class="mt-3 flex gap-2">
				<input class="input font-mono" readonly value={form.secret} aria-label={m.wh_secret()} />
				<button type="button" class="btn-secondary" onclick={() => copy(String(form.secret))}>
					{copied ? m.copied() : m.copy()}
				</button>
			</div>
		</section>
	{/if}

	<section aria-labelledby="new-webhook" class="card p-6">
		<h2 id="new-webhook" class="text-base font-semibold text-text">{m.wh_new()}</h2>
		<p class="mt-1 mb-4 text-sm text-text-muted">{m.wh_hint()}</p>
		<form
			method="POST"
			action="?/create"
			class="flex flex-col gap-4"
			{@attach fromAction(enhance, () => () => {
				creating = true;
				copied = false;
				return async ({ update }) => {
					creating = false;
					await update();
				};
			})}
		>
			{#if form && 'error' in form && form.error}<ErrorBanner messages={String(form.error)} />{/if}
			<div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
				<TextField
					name="name"
					label={m.wh_name()}
					required
					maxlength={200}
					value={values?.name ?? ''}
					errors={errors.name}
				/>
				<TextField
					name="url"
					label={m.wh_url()}
					required
					maxlength={2048}
					hint={m.wh_url_hint()}
					value={values?.url ?? ''}
					errors={errors.url}
				/>
			</div>
			<fieldset aria-describedby={errors.events ? 'wh-events-error' : undefined}>
				<legend class="mb-2 text-sm font-medium text-text">{m.wh_events()}</legend>
				<div class="grid grid-cols-1 gap-2 sm:grid-cols-2">
					{#each data.events as ev (ev.value)}
						<Checkbox
							name="event__{ev.value}"
							label={ev.label}
							checked={values?.events?.includes(ev.value) ?? false}
						/>
					{/each}
				</div>
				{#if errors.events}<p id="wh-events-error" class="field-error mt-1">{errors.events.join(' ')}</p>{/if}
			</fieldset>
			<Checkbox name="verify_tls" label={m.wh_verify_tls()} checked={values?.verify_tls ?? true} />
			<div class="flex justify-end">
				<button type="submit" class="btn-primary" disabled={creating}>
					{creating ? m.saving() : m.wh_new()}
				</button>
			</div>
		</form>
	</section>

	<section aria-labelledby="webhook-list" class="card">
		<h2 id="webhook-list" class="border-b border-border px-4 py-3 text-base font-semibold text-text">
			{m.wh_title()}
		</h2>
		{#if data.loadError}
			<div class="p-4">
				<ErrorBanner messages={data.loadError} onretry={() => goto(page.url.href, { refreshAll: true })} />
			</div>
		{:else if data.hooks.length === 0}
			<EmptyState title={m.empty_title({ name: m.wh_title().toLowerCase() })} body={m.wh_hint()} />
		{:else}
			<div class="relative overflow-x-auto">
				<table class="w-full text-left text-sm">
					<thead class="border-b border-border bg-page text-text-muted">
						<tr>
							<th scope="col" class="h-10 px-4 font-medium">{m.wh_name()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.wh_events()}</th>
							<th scope="col" class="h-10 px-4 font-medium">{m.wh_enabled()}</th>
							<th scope="col" class="h-10 px-4 text-right font-medium">
								<span class="sr-only">{m.actions()}</span>
							</th>
						</tr>
					</thead>
					<tbody>
						{#each data.hooks as hook (hook.id)}
							<tr class="border-b border-border last:border-0">
								<td class="px-4 py-2 text-text">
									<a class="link font-medium" href="/settings/webhooks/{hook.id}">{hook.name}</a>
									<p class="max-w-xs truncate text-xs text-text-muted">{hook.url}</p>
								</td>
								<td class="px-4 py-2 text-text">{hook.events.map((e) => label.get(e) ?? e).join(', ')}</td>
								<td class="px-4 py-2 text-text">{hook.enabled ? m.yes() : m.wh_off()}</td>
								<td class="px-4 py-2">
									<div class="flex justify-end gap-1">
										<form method="POST" action="?/ping" {@attach fromAction(enhance, ping)}>
											<input type="hidden" name="id" value={hook.id} />
											<button type="submit" class="btn-ghost h-8" aria-label="{m.wh_test()}: {hook.name}">
												{m.wh_test()}
											</button>
										</form>
										<form
											method="POST"
											action="?/toggle"
											{@attach fromAction(enhance, () => () => async ({ update }) => {
												await update();
												toast.success(m.wh_saved());
											})}
										>
											<input type="hidden" name="id" value={hook.id} />
											<input type="hidden" name="enabled" value={hook.enabled ? 'false' : 'true'} />
											<button
												type="submit"
												class="btn-ghost h-8"
												aria-label="{hook.enabled ? m.wh_disable() : m.wh_enable()}: {hook.name}"
											>
												{hook.enabled ? m.wh_disable() : m.wh_enable()}
											</button>
										</form>
										<button
											type="button"
											class="btn-ghost h-8 text-danger-text hover:text-danger-text"
											aria-label="{m.wh_delete()}: {hook.name}"
											onclick={() => {
												deleting = { id: hook.id, name: hook.name };
												deleteOpen = true;
											}}
										>
											{m.wh_delete()}
										</button>
									</div>
								</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		{/if}
	</section>
</div>

{#if deleting}
	<DeleteConfirmModal
		bind:open={deleteOpen}
		endpoint="webhooks"
		id={deleting.id}
		name={deleting.name}
		action="?/delete"
		withCascade={false}
		title={m.wh_delete_title({ name: deleting.name })}
		body={m.wh_delete_body()}
		confirmLabel={m.wh_delete()}
		doneText={m.wh_deleted()}
	/>
{/if}
