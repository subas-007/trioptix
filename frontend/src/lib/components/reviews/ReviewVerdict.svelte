<script lang="ts">
	import { fromAction } from 'svelte/attachments';
	import { enhance } from '$app/forms';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import ModalFrame from '#lib/components/Modals/ModalFrame.svelte';
	import TextArea from '#lib/components/fields/TextArea.svelte';

	/**
	 * The reviewer's two buttons and the verdict dialog (Spec §6.9). A request for changes says what.
	 * Posts to the page's `review` action (`#lib/server/reviews.ts`). Placed in the page's actions.
	 */
	let {
		reviewId,
		validateLabel,
		validateBody
	}: {
		reviewId: string;
		/** "Validate audit", "Validate risk assessment". */
		validateLabel: string;
		validateBody: string;
	} = $props();

	let open = $state(false);
	let verdict = $state<'validate' | 'request-changes'>('validate');
	let busy = $state(false);
	let error = $state<string | null>(null);

	const ask = (v: 'validate' | 'request-changes') => {
		verdict = v;
		error = null;
		open = true;
	};
</script>

<button type="button" class="btn-primary" onclick={() => ask('validate')}>{validateLabel}</button>
<button type="button" class="btn-secondary" onclick={() => ask('request-changes')}>
	{m.rv_request_changes()}
</button>

<ModalFrame
	bind:open
	title={verdict === 'validate' ? validateLabel : m.rv_request_changes()}
	description={verdict === 'validate' ? validateBody : m.rv_changes_body()}
>
	<form
		method="POST"
		action="?/review"
		class="flex flex-col gap-4"
		{@attach fromAction(enhance, () => () => {
			busy = true;
			error = null;
			return async ({ result, update }) => {
				busy = false;
				if (result.type === 'success') {
					open = false;
					toast.success(m.updated());
				} else if (result.type === 'failure') {
					const d = result.data as Record<string, unknown> | undefined;
					error = String(d?.reviewError ?? d?.actionError ?? m.error_403_body());
					return;
				}
				await update();
			};
		})}
	>
		{#if error}<ErrorBanner messages={error} />{/if}
		<input type="hidden" name="id" value={reviewId} />
		<input type="hidden" name="verdict" value={verdict} />
		<TextArea
			name="observation"
			label={m.f_observation()}
			maxlength={5000}
			required={verdict === 'request-changes'}
		/>
		<div class="flex justify-end gap-2">
			<button type="button" class="btn-secondary" onclick={() => (open = false)}>{m.cancel()}</button>
			<button type="submit" class="btn-primary" disabled={busy}>
				{busy ? m.saving() : verdict === 'validate' ? validateLabel : m.rv_request_changes()}
			</button>
		</div>
	</form>
</ModalFrame>
