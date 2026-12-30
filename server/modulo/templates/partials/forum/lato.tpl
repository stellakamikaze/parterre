<section class="riquadro">
	<h2 class="riquadro-titolo">Chi ha fatto Parterre e perché</h2>
	<ul class="origini list-unstyled">
		<li><a href="https://forum.stellakamikaze.org/siamo-gia-marginali">Siamo già marginali?</a>Il saggio sulla dead internet theory</li>
		<li><a href="https://forum.stellakamikaze.org/la-premessa">La premessa di Parterre</a>Perché esiste questo forum</li>
		<li><a href="https://computerclub.stellakamikaze.org/" rel="noopener" data-club="Computer Club">Computer Club</a>Il club di Milano che ha fatto Parterre</li>
	</ul>
</section>
{{{ if ultimi.length }}}
<section class="riquadro">
	<h2 class="riquadro-titolo">Ultimi messaggi</h2>
	<ul class="ultimi list-unstyled">
		{{{ each ultimi }}}
		<li>
			{{buildAvatar(./chi, "32px", true)}}
			<div>
				<a class="ultimi-tema" href="{config.relative_path}/topic/{./slug}/{./indice}">{./titolo}</a>
				<span>{{txDisplayname(./chi)}}, <span class="timeago" title="{./quando}"></span></span>
				<a class="ultimi-dove" href="{config.relative_path}/category/{./sezione.slug}">{./sezione.name}</a>
			</div>
		</li>
		{{{ end }}}
	</ul>
</section>
{{{ end }}}
{{{ if attivi.length }}}
<section class="riquadro">
	<h2 class="riquadro-titolo">Chi ha scritto nelle ultime 24 ore</h2>
	<p class="attivi">{{{ each attivi }}}<a href="{config.relative_path}/user/{./userslug}">{{buildAvatar(@value, "20px", true)}} {{txDisplayname(@value)}}</a> {{{ end }}}{{{ if altri }}}<span>e altri {altri}</span>{{{ end }}}</p>
</section>
{{{ end }}}
{{{ if numeri }}}
<section class="riquadro">
	<h2 class="riquadro-titolo">Il forum in numeri</h2>
	<dl class="numeri">
		<div><dt>Discussioni</dt><dd>{formattedNumber(numeri.discussioni)}</dd></div>
		<div><dt>Messaggi</dt><dd>{formattedNumber(numeri.messaggi)}</dd></div>
		<div><dt>Iscritti</dt><dd>{formattedNumber(numeri.iscritti)}</dd></div>
		<div class="solo-svelati"><dt>di cui personaggi</dt><dd>{formattedNumber(numeri.personaggi)}</dd></div>
		<div class="solo-svelati"><dt>di cui persone</dt><dd>{formattedNumber(numeri.persone)}</dd></div>
	</dl>
</section>
{{{ end }}}
