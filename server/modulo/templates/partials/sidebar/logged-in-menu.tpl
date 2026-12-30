<li id="user_label" class="nav-item dropdown usermenu" title="{user.username}">
	<!-- IMPORT partials/sidebar/user-menu.tpl -->
</li>

{{{ if (config.searchEnabled && user.privileges.search:content) }}}
<li component="sidebar/search" class="nav-item search dropdown position-relative" title="{{tx("global:header.search")}}">
<!-- IMPORT partials/sidebar/search.tpl -->
</li>
{{{ end }}}

<li component="notifications" class="nav-item notifications dropdown" title="{{tx("global:header.notifications")}}">
<!-- IMPORT partials/sidebar/notifications.tpl -->
</li>

{{{ if canChat }}}
<li class="nav-item chats dropdown" title="{{tx("global:header.chats")}}">
<!-- IMPORT partials/sidebar/chats.tpl -->
</li>
{{{ end }}}

<li component="sidebar/drafts" class="nav-item drafts dropdown" title="{{tx("global:header.drafts")}}">
<!-- IMPORT partials/sidebar/drafts.tpl -->
</li>