<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from '../ErrorBanner.svelte';
	import ModalFrame from './ModalFrame.svelte';

	/** A yes/no question before an action that overrides a rule (e.g. "Mark as done anyway"). */
	let {
		open = $bindable(false),
		title,
		body,
		confirmLabel,
		busy = false,
		error = null,
		onconfirm
	}: {
		open?: boolean;
		title: string;
		body: string;
		confirmLabel: string;
		busy?: boolean;
		/** Why the action failed; the dialog stays open and shows it. */
		error?: string | null;
		onconfirm: () => void;
	} = $props();
</script>

<ModalFrame bind:open {title} description={body}>
	{#if error}<div class="mb-4"><ErrorBanner messages={error} /></div>{/if}
	<div class="flex justify-end gap-2">
		<button type="button" class="btn-secondary" onclick={() => (open = false)}>{m.cancel()}</button>
		<button type="button" class="btn-primary" disabled={busy} onclick={onconfirm}>
			{busy ? m.saving() : confirmLabel}
		</button>
	</div>
</ModalFrame>
