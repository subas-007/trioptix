<script lang="ts">
	import ModelTable from '#lib/components/ModelTable.svelte';
	import CreateModal from '#lib/components/Modals/CreateModal.svelte';

	let { data } = $props();
	let createOpen = $state(false);
</script>

{#key data.urlModel}
	<ModelTable
		urlModel={data.urlModel}
		rows={data.rows}
		loadError={data.loadError}
		choices={data.choices}
		filterOptions={data.filterOptions}
		permissions={data.user.permissions}
		canAdd={data.canAdd}
		ignoredFilters={data.ignoredFilters}
		exportHref={data.exportHref}
		onadd={() => (createOpen = true)}
	/>
	{#if data.form}
		<CreateModal
			bind:open={createOpen}
			urlModel={data.urlModel}
			data={data.form}
			choices={data.choices}
			permissionOptions={data.permissionOptions}
		/>
	{/if}
{/key}
