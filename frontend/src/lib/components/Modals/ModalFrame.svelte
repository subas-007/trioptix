<script lang="ts">
	import { Dialog } from 'bits-ui';
	import type { Snippet } from 'svelte';
	import { m } from '#lib/paraglide/messages.js';

	/** The one dialog frame (P3): focus trapped, Esc and the close button dismiss, focus returns. */
	let {
		open = $bindable(false),
		title,
		description,
		wide = false,
		children
	}: {
		open?: boolean;
		title: string;
		description?: string;
		/** A form in two columns (create dialogs) needs the room. */
		wide?: boolean;
		children: Snippet;
	} = $props();
</script>

<Dialog.Root bind:open>
	<Dialog.Portal>
		<Dialog.Overlay class="fixed inset-0 z-40 bg-scrim" />
		<Dialog.Content
			class={[
				'fixed top-1/2 left-1/2 z-50 max-h-[90vh] -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-lg border border-border bg-surface p-6 shadow-xl',
				wide ? 'w-[min(48rem,calc(100vw-2rem))]' : 'w-[min(36rem,calc(100vw-2rem))]'
			]}
		>
			<div class="mb-4 flex items-start justify-between gap-4">
				<div>
					<Dialog.Title class="font-heading text-lg font-semibold text-text">{title}</Dialog.Title>
					{#if description}
						<Dialog.Description class="mt-1 text-sm text-text-muted">{description}</Dialog.Description>
					{/if}
				</div>
				<Dialog.Close class="btn-ghost h-8" aria-label={m.close()}>
					<svg aria-hidden="true" viewBox="0 0 24 24" class="size-4 fill-none stroke-current stroke-2">
						<path d="M6 6l12 12M18 6 6 18" />
					</svg>
				</Dialog.Close>
			</div>
			{@render children()}
		</Dialog.Content>
	</Dialog.Portal>
</Dialog.Root>
