<div data-widget-area="header">
	{{{ each widgets.header }}}
	{{widgets.header.html}}
	{{{ end }}}
</div>
{{{ if accesa }}}
<section class="accesa">
	<div class="accesa-testo">
		<h1 class="accesa-capo">La discussione più infuocata {accesa.periodo}</h1>
		<h2 class="accesa-titolo"><a href="{config.relative_path}/topic/{accesa.slug}">{accesa.titolo}</a></h2>
		{{{ if accesa.frase }}}
		<blockquote class="accesa-frase">
			<p><a href="{config.relative_path}/post/{accesa.pid}">{accesa.frase}</a></p>
			<footer>{txDisplayname(accesa.chi)}, <span class="timeago" title="{accesa.quando}"></span></footer>
		</blockquote>
		{{{ end }}}
		<p class="accesa-conto">{{tx("forum:messaggi", accesa.messaggi)}} di {accesa.autori} iscritti in <a href="{config.relative_path}/category/{accesa.sezione.slug}">{accesa.sezione.name}</a></p>
	</div>
	<div class="accesa-due">
		{{{ each accesa.due }}}
		<a href="{config.relative_path}/user/{./userslug}">{{buildAvatar(@value, "112px", true)}}<span class="di-chi" data-uid="{./uid}">{./username}</span></a>
		{{{ end }}}
		{{{ if accesa.volte }}}<p>Si sono risposti {accesa.volte} volte</p>{{{ end }}}
	</div>
</section>
{{{ else }}}
<h1>Parterre</h1>
{{{ end }}}
<!-- IMPORT partials/forum/avviso.tpl -->
<div class="colonne">
	<div>
		{{{ each gruppi }}}
		<details class="categoria" open>
			<summary><h2>{./nome}</h2></summary>
			<ul class="categories-list list-unstyled" itemscope itemtype="http://www.schema.org/ItemList">
				{{{ each ./sezioni }}}
				<!-- IMPORT partials/categories/item.tpl -->
				{{{ end }}}
			</ul>
		</details>
		{{{ end }}}
	</div>
	<aside class="lato">
		<!-- IMPORT partials/forum/lato.tpl -->
		<div data-widget-area="sidebar">
			{{{ each widgets.sidebar }}}
			{{widgets.sidebar.html}}
			{{{ end }}}
		</div>
	</aside>
</div>
<div data-widget-area="footer">
	{{{ each widgets.footer }}}
	{{widgets.footer.html}}
	{{{ end }}}
</div>
