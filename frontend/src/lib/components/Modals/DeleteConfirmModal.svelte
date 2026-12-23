<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import { modelLabel } from '#lib/utils/modelNames.ts';
	import ErrorBanner from '../ErrorBanner.svelte';
	import ModalFrame from './ModalFrame.svelte';

	/** Delete with the cascade shown first (FR-IAM-03); folders ask for their name (§11.4). */
	let {
		open = $bindable(false),
		endpoint,
		id,
		name,
		confirmByName = false,
		action = '?/delete',
		withCascade = true,
		title,
		body,
		confirmLabel,
		doneText,
		ondeleted
	}: {
		open?: boolean;
		endpoint: string;
		id: string;
		name: string;
		confirmByName?: boolean;
		action?: string;
		/** false for objects with nothing beneath them (e.g. an access token). */
		withCascade?: boolean;
		/** Wording for an action that is not called Delete (Unload, Revoke). Defaults say Delete. */
		title?: string;
		body?: string;
		confirmLabel?: string;
		doneText?: string;
		ondeleted?: () => void;
	} = $props();

	let cascade = $state<Record<string, number> | null>(null);
	let failure = $state<string | string[] | null>(null);
	let typed = $state('');
	let busy = $state(false);

	$effect(() => {
		if (!open) return;
		cascade = null;
		failure = null;
		typed = '';
		if (!withCascade) {
			cascade = {};
			return;
		}
		const target = `/fe-api/${endpoint}/${id}/cascade-info/`;
		fetch(target, { headers: { Accept: 'application/json' } })
			.then(async (res) => {
				if (res.ok) cascade = ((await res.json()) as { objects: Record<string, number> }).objects;
				else failure = res.status === 403 ? m.error_403_body() : m.error_500_body();
			})
			.catch(() => (failure = m.server_unreachable()));
	});

	const others = $derived(
		cascade
			? Object.entries(cascade)
					.filter(([, n]) => n > 0)
					.flatMap(([model, n]) => {
						const label = modelLabel(model);
						return label ? [[label, n] as const] : [];
					})
			: []
	);
	// The cascade is shown before Delete can be pressed (FR-IAM-03).
	const canDelete = $derived(
		!busy && cascade !== null && failure === null && (!confirmByName || typed === name)
	);
</script>

<ModalFrame bind:open title={title ?? m.delete_title({ name })} description={body ?? m.delete_body()}>
	<form
		method="POST"
		{action}
		class="flex flex-col gap-4"
		{@attach fromAction(enhance, () => () => {
			busy = true;
			return async ({ result, update }) => {
				busy = false;
				if (result.type === 'success') {
					open = false;
					toast.success(doneText ?? m.deleted({ name }));
					// A detail page leaves for the list; reloading it would only find the object gone.
					if (ondeleted) ondeleted();
					else await update();
				} else if (result.type === 'failure') {
					const reason = result.data?.deleteError;
					failure = Array.isArray(reason) ? reason.map(String) : String(reason ?? m.non_field_error());
				} else {
					await update();
				}
			};
		})}
	>
		<input type="hidden" name="id" value={id} />
		<ErrorBanner messages={failure} />
		{#if others.length}
			<div class="text-sm text-text">
				<p class="mb-1 font-medium">{m.delete_cascade()}</p>
				<ul class="list-disc pl-5 text-text-muted">
					{#each others as [model, count] (model)}
						<li>{model}: {count}</li>
					{/each}
				</ul>
			</div>
		{/if}
		{#if confirmByName}
			<div>
				<label class="label" for="confirm-name">{m.delete_type_name({ name })}</label>
				<input id="confirm-name" class="input" autocomplete="off" bind:value={typed} />
			</div>
		{/if}
		<div class="flex justify-end gap-2">
			<button type="button" class="btn-secondary" onclick={() => (open = false)}>{m.cancel()}</button>
			<button type="submit" class="btn-danger" disabled={!canDelete}>
				{confirmLabel ?? m.action_delete()}
			</button>
		</div>
	</form>
</ModalFrame>
