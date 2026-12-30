<meta itemprop="datePublished" content="{./timestampISO}">
{{{ if ./editedISO }}}<meta itemprop="dateModified" content="{./editedISO}">{{{ end }}}
<div itemprop="author" itemscope itemtype="https://schema.org/Person">
	<meta itemprop="name" content="{{txDisplayname(./user)}}">
	{{{ if ./user.userslug }}}<meta itemprop="url" content="{sito}/user/{./user.userslug}">{{{ end }}}
</div>
