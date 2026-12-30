<header component="navbar" class="barra d-none d-lg-block">
	<div class="largo">
		<!-- IMPORT partials/forum/marchio.tpl -->
		<nav aria-label="Menu principale">
			<ul id="main-nav" class="list-unstyled">
				{{{ each navigation }}}
				{{{ if displayMenuItem(@root, @index) }}}
				<li class="nav-item {./class}">
					<a class="nav-link navigation-link" href="{./route}" {{{ if ./id }}}id="{./id}"{{{ end }}}{{{ if ./targetBlank }}} target="_blank"{{{ end }}}>{{tx(./text)}} <span component="navigation/count" class="badge {{{ if !./content }}}hidden{{{ end }}}">{./content}</span></a>
				</li>
				{{{ end }}}
				{{{ end }}}
			</ul>
		</nav>
		<button type="button" class="svela" data-svela><i class="fa fa-fw fa-masks-theater" aria-hidden="true"></i> <span class="svela-testo">Rivela i personaggi</span></button>
		{{{ if config.loggedIn }}}
		<ul id="logged-in-menu" class="barra-persona list-unstyled">
			<!-- IMPORT partials/sidebar/logged-in-menu.tpl -->
		</ul>
		{{{ else }}}
		<ul id="logged-out-menu" class="barra-persona list-unstyled">
			<li><a class="nav-link" href="{relative_path}/login"><i class="fa fa-fw fa-user" aria-hidden="true"></i> {{tx("global:login")}}</a></li>
			{{{ if allowRegistration }}}<li><a class="nav-link" href="{relative_path}/register"><i class="fa fa-fw fa-clipboard" aria-hidden="true"></i> {{tx("global:register")}}</a></li>{{{ end }}}
		</ul>
		{{{ end }}}
	</div>
</header>
