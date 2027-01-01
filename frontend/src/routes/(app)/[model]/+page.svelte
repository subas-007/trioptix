<script lang="ts">
	import { toast } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';
	import { inSentence } from '#lib/utils/case.ts';
	import InlineDrawer from '#lib/components/InlineDrawer.svelte';
	import ModelForm from '#lib/components/ModelForm.svelte';
	import ModelTable from '#lib/components/ModelTable.svelte';
	import { getModel } from '#lib/utils/crud.ts';
	import { closeDrawer } from '#lib/utils/drawers.svelte.ts';

	let { data } = $props();
	const def = $derived(getModel(data.urlModel)!);
	const DRAWER = 'create-drawer';
	// Another list starts with its drawer closed.
	$effect(() => {
		void data.urlModel;
		return () => closeDrawer(DRAWER);
	});
</script>

{#key data.urlModel}
	<ModelTable
		urlModel={data.urlModel}
		rows={data.rows}
		loadError={data.loadError}
		choices={data.choices}
		filterOptions={data.filterOptions}
		schema={data.schema}
		permissions={data.user.permissions}
		canAdd={data.canAdd}
		ignoredFilters={data.ignoredFilters}
		exportHref={data.exportHref}
		zipHref={data.zipHref}
		addId={DRAWER}
	>
		{#snippet creator()}
			{#if data.form}
				<InlineDrawer id={DRAWER} title={m.add_model({ name: inSentence(def.singular()) })}>
					{#snippet children({ close })}
						<ModelForm
							urlModel={data.urlModel}
							mode="create"
							data={data.form!}
							action="?/create"
							choices={data.choices}
							permissionOptions={data.permissionOptions}
							schema={data.schema}
							sticky
							oncancel={close}
							onsaved={(msg) => {
								close();
								toast.success(msg.text);
							}}
						/>
					{/snippet}
				</InlineDrawer>
			{/if}
		{/snippet}
	</ModelTable>
{/key}
