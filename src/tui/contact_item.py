# Fluidus - Serverless end-to-end encrypted messenger
# Copyright (C) 2026  Viren Sahti
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
from textual.widgets import Label, ListItem

from ..config import UNREAD_MAX


class ContactItem(ListItem):
    def __init__(
        self,
        name,
        chat_started,
        incoming_request,
        blocked,
        pending,
        clear_pending,
        verified,
        session_established,
        unread_count,
        online=False,
        typing=False,
    ):
        parts = []
        if unread_count > 0:
            badge = (
                f"({unread_count})"
                if unread_count < UNREAD_MAX
                else "(99+)"
            )
            parts.append(badge)
        parts.append(name)
        if verified:
            parts.append("*")
        if online and session_established:
            parts.append("●")
        if typing and session_established:
            parts.append("(typing)")
        if pending == 2:
            parts.append("[accept?]")
        elif blocked:
            parts.append("[BLOCKED]")
        elif clear_pending:
            parts.append("[clear?]")
        elif pending == 1:
            parts.append("[waiting]")
        elif incoming_request:
            parts.append("[chat req]")
        elif chat_started and session_established:
            parts.append("[active]")
        elif chat_started:
            parts.append("[legacy]")
        label = " ".join(parts)
        self.label_text = label
        super().__init__(Label(label))
        self.contact_name = name