<li component="categories/category" data-cid="{./cid}" class="sezione category-{./cid} {./unread-class}">
	<meta itemprop="name" content="{./name}">
	{{buildCategoryIcon(@value, "44px", "sezione-tessera")}}
	<div class="sezione-testo">
		<h3 class="title sezione-nome text-break"><!-- IMPORT partials/categories/link.tpl -->{{{ if ./nuovo }}}<span class="nuovo">Nuovo</span>{{{ end }}}</h3>
		{{{ if ./description }}}<p class="sezione-descrizione">{./description}</p>{{{ end }}}
		{{{ if (!config.hideSubCategories && ./children.length) }}}
		<!-- IMPORT partials/categories/children.tpl -->
		{{{ end }}}
	</div>
	{{{ if !./link }}}
	<dl class="sezione-conti">
		<div><dt>Discussioni</dt><dd>{humanReadableNumber(./totalTopicCount, 0)}</dd></div>
		<div><dt>Messaggi</dt><dd>{humanReadableNumber(./totalPostCount, 0)}</dd></div>
	</dl>
	{{{ if (./teaser && ./teaser.timestampISO) }}}
	<div class="sezione-ultimo">
		{{buildAvatar(./teaser.user, "40px", true)}}
		<div>
			<a class="sezione-tema" href="{config.relative_path}/post/{./teaser.pid}">{./teaser.topic.title}</a>
			<span>{{txDisplayname(./teaser.user)}}, <span class="timeago" title="{./teaser.timestampISO}"></span></span>
		</div>
	</div>
	{{{ else }}}
	<p class="sezione-ultimo sezione-vuota">{{tx("forum:vuota")}}</p>
	{{{ end }}}
	{{{ end }}}
</li>
