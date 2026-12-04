// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useTranslation } from '@/contexts/LocaleContext';
import { useCallback, useEffect, useRef, useState } from 'react';
import { ProductSpinner } from '@/common/Spinner';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { useChat } from '@/lib/useChat';
import type { Conversation } from '@/types/chat';
import {
	conversationsApi,
	toConversation,
	type ConversationSummary,
	type ConversationDetail,
} from '@/api/conversations';
import { semanticCompilationApi } from '@/api/settings';
import { connectionsApi } from '@/api/connections';
import { ChatSidebar } from './ChatSidebar';
import { MessageList } from './MessageList';
import { ChatInput } from './ChatInput';
import { SemanticNotReady } from './SemanticNotReady';

export const ChatView = () => {
	const { t: translateUI } = useTranslation();

	const router = useRouter();
	const pathname = usePathname();
	const searchParams = useSearchParams();
	const rawFocus = searchParams.get('focus');
	const focusId = rawFocus != null && rawFocus.trim() !== '' ? rawFocus.trim() : null;

	const [activeConvId, setActiveConvId] = useState<string | null>(focusId);
	const [sidebarOpen, setSidebarOpen] = useState(false);
	const [conversations, setConversations] = useState<Conversation[]>([]);
	const [sidebarLoading, setSidebarLoading] = useState(true);
	const [messageListLoading, setMessageListLoading] = useState<boolean>(focusId != null);
	const [databases, setDatabases] = useState<string[]>([]);
	const [targetDatabase, setTargetDatabase] = useState('');
	const [databaseLoadFailed, setDatabaseLoadFailed] = useState(false);

	useEffect(() => {
		let active = true;
		void connectionsApi
			.getAll()
			.then((result) => {
				if (!active) return;
				if (result.error) {
					setDatabaseLoadFailed(true);
					return;
				}
				setDatabases(
					[...new Set(result.data.map((connection) => connection.database_name))].sort(),
				);
			})
			.catch(() => {
				if (active) setDatabaseLoadFailed(true);
			});
		return () => {
			active = false;
		};
	}, []);
	// null = still checking; false = semantic layer missing (block the chat area).
	const [semanticReady, setSemanticReady] = useState<boolean | null>(null);
	const loadedFocusRef = useRef<string | null>(null);

	const {
		messages,
		setMessages,
		steps,
		liveSql,
		isLoading,
		sendMessage,
		resumeIfRunning,
		stopGeneration,
		clearConversation,
	} = useChat();

	const updateFocusInUrl = useCallback(
		(id: string | null) => {
			const params = new URLSearchParams(searchParams.toString());
			if (id) {
				params.set('focus', id);
			} else {
				params.delete('focus');
			}
			const query = params.toString();
			router.replace(query ? `${pathname}?${query}` : pathname, { scroll: false });
		},
		[router, pathname, searchParams],
	);

	const refreshConversations = useCallback(async () => {
		try {
			const summaries = await conversationsApi.list();
			setConversations(
				summaries.map((s: ConversationSummary) => ({
					id: s.id,
					title: s.title || translateUI('New conversation'),
					messages: [],
					createdAt: new Date(s.created_at).getTime(),
				})),
			);
		} catch {
			// ignore fetch errors
		}
	}, [translateUI]);

	// First load. `sidebarLoading` already starts true, so nothing is set up front.
	useEffect(() => {
		let cancelled = false;
		const loadSidebar = async () => {
			await refreshConversations();
			if (!cancelled) setSidebarLoading(false);
		};
		void loadSidebar();

		semanticCompilationApi
			.getStatus()
			.then((res) => {
				if (!cancelled) setSemanticReady(res.calculated);
			})
			.catch(() => {
				if (!cancelled) setSemanticReady(false);
			});
		return () => {
			cancelled = true;
		};
	}, [refreshConversations]);

	// When the URL stops naming a conversation, nothing is left to load. That is
	// state following a prop, so it is adjusted while rendering instead of by an
	// effect that would clear it a commit late.
	const [previousFocusId, setPreviousFocusId] = useState(focusId);
	if (previousFocusId !== focusId) {
		setPreviousFocusId(focusId);
		if (focusId == null) setMessageListLoading(false);
	}

	useEffect(() => {
		if (!focusId) {
			loadedFocusRef.current = null;
			return;
		}
		if (loadedFocusRef.current === focusId) return;
		loadedFocusRef.current = focusId;
		clearConversation();

		let active = true;
		const loadFocused = async () => {
			setMessageListLoading(true);
			try {
				const detail: ConversationDetail = await conversationsApi.get(focusId);
				if (!active) return;
				const conv = toConversation(detail);
				setActiveConvId(detail.id);
				setMessages(conv.messages);
				resumeIfRunning(detail.id);
			} catch {
				if (!active) return;
				loadedFocusRef.current = null;
				updateFocusInUrl(null);
			} finally {
				if (active) setMessageListLoading(false);
			}
		};
		void loadFocused();
		return () => {
			active = false;
		};
	}, [focusId, setMessages, resumeIfRunning, clearConversation, updateFocusInUrl]);

	const handleNewChat = useCallback(async () => {
		clearConversation();
		setActiveConvId(null);
		setSidebarOpen(false);
		loadedFocusRef.current = null;
		updateFocusInUrl(null);
		await refreshConversations();
	}, [clearConversation, refreshConversations, updateFocusInUrl]);

	const handleSelectConversation = useCallback(
		async (id: string) => {
			if (id === activeConvId) {
				setSidebarOpen(false);
				updateFocusInUrl(id);
				return;
			}

			clearConversation();
			setMessageListLoading(true);
			try {
				const detail: ConversationDetail = await conversationsApi.get(id);
				const conv = toConversation(detail);
				loadedFocusRef.current = id;
				setActiveConvId(id);
				setMessages(conv.messages);
				resumeIfRunning(id);
				setSidebarOpen(false);
				updateFocusInUrl(id);
			} catch {
				// ignore fetch errors
			} finally {
				setMessageListLoading(false);
			}
		},
		[activeConvId, setMessages, resumeIfRunning, clearConversation, updateFocusInUrl],
	);

	const handleRename = useCallback(
		async (id: string, title: string) => {
			try {
				await conversationsApi.rename(id, title);
				await refreshConversations();
			} catch {
				// ignore
			}
		},
		[refreshConversations],
	);

	const handleDelete = useCallback(
		async (id: string) => {
			try {
				await conversationsApi.delete(id);
				if (activeConvId === id) {
					clearConversation();
					setActiveConvId(null);
					loadedFocusRef.current = null;
					updateFocusInUrl(null);
				}
				await refreshConversations();
			} catch {
				// ignore
			}
		},
		[activeConvId, clearConversation, refreshConversations, updateFocusInUrl],
	);

	const handleSend = useCallback(
		async (text: string): Promise<boolean> => {
			let convId = activeConvId;
			if (!convId) {
				try {
					const title = text.slice(0, 50) || 'New conversation';
					const created = await conversationsApi.create(title);
					convId = created.id;
					loadedFocusRef.current = convId;
					setActiveConvId(convId);
					updateFocusInUrl(convId);
					refreshConversations();
				} catch {
					return false;
				}
			}
			return sendMessage(text, convId, targetDatabase || undefined);
		},
		[activeConvId, sendMessage, refreshConversations, updateFocusInUrl, targetDatabase],
	);

	return (
		<div className="flex h-full bg-surface-default dark:bg-[#0b0b0d]">
			<ChatSidebar
				conversations={conversations}
				activeId={activeConvId}
				onSelect={handleSelectConversation}
				onNewChat={handleNewChat}
				onRename={handleRename}
				onDelete={handleDelete}
				isOpen={sidebarOpen}
				onToggle={() => setSidebarOpen((o) => !o)}
				sidebarLoading={sidebarLoading}
			/>

			<main className="flex min-w-0 flex-1 flex-col">
				{semanticReady == null ? (
					<div className="flex flex-1 items-center justify-center">
						<ProductSpinner aria-label={translateUI('Checking semantic layer')} />
					</div>
				) : !semanticReady ? (
					<SemanticNotReady />
				) : (
					<>
						<MessageList
							messages={messages}
							isLoading={isLoading}
							steps={steps}
							liveSql={liveSql}
							messageListLoading={messageListLoading}
						/>

						{databases.length > 0 && (
							<div className="border-t border-zinc-200 px-4 pt-3">
								<label className="mx-auto flex max-w-3xl items-center gap-3 text-sm text-secondary">
									{translateUI('Query database')}
									<select
										value={targetDatabase}
										onChange={(event) => setTargetDatabase(event.target.value)}
										disabled={isLoading}
										className="min-w-0 flex-1 rounded-lg border border-zinc-200 bg-surface-default px-3 py-2 text-heading"
									>
										<option value="">
											{translateUI('All connected databases')}
										</option>
										{databases.map((database) => (
											<option key={database} value={database}>
												{database}
											</option>
										))}
									</select>
								</label>
							</div>
						)}
						{databaseLoadFailed && (
							<p role="status" className="px-4 text-sm text-secondary">
								{translateUI(
									'Could not load query databases. Refresh to try again.',
								)}
							</p>
						)}
						<ChatInput
							onSend={handleSend}
							onStop={stopGeneration}
							isLoading={isLoading}
						/>
					</>
				)}
			</main>
		</div>
	);
};
