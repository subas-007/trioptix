<script lang="ts">
	import type { SuperValidated } from 'sveltekit-superforms';
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import { getModel, type UrlModel } from '#lib/utils/crud.ts';
	import type { Choice } from '#lib/types.ts';
	import ModelForm from '../ModelForm.svelte';
	import ModalFrame from './ModalFrame.svelte';

	let {
		open = $bindable(false),
		urlModel,
		data,
		choices,
		permissionOptions,
		refs,
		action = '?/create',
		onsaved
	}: {
		open?: boolean;
		urlModel: UrlModel;
		data: SuperValidated<Record<string, unknown>, { type: 'success' | 'error'; text: string; id?: string }>;
		choices?: Record<string, Choice[]>;
		permissionOptions?: Choice[];
		/** Labels of preset FK values (e.g. the risk assessment a new scenario belongs to). */
		refs?: Record<string, string>;
		action?: string;
		/** After the toast, e.g. to open the new object. */
		onsaved?: (id: string | undefined) => void;
	} = $props();
	const def = $derived(getModel(urlModel)!);
</script>

<ModalFrame bind:open wide title={m.add_model({ name: def.singular() })}>
	{#key urlModel}
		<ModelForm
			{urlModel}
			mode="create"
			{data}
			{action}
			{choices}
			{permissionOptions}
			{refs}
			oncancel={() => (open = false)}
			onsaved={(msg) => {
				open = false;
				toast.success(msg.text);
				onsaved?.(msg.id);
			}}
		/>
	{/key}
</ModalFrame>
