// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import type { Metadata } from 'next';
import { cookies, headers } from 'next/headers';
import { LocaleProvider } from '@/contexts/LocaleContext';
import { LOCALE_COOKIE, resolveLocale } from '@/lib/i18n';
import { Geist_Mono } from 'next/font/google';
import { TooltipProvider } from '@nvidia/foundations-react-core';
import {
	HydrationBoundary,
	QueryClient,
	dehydrate,
	type DehydratedState,
} from '@tanstack/react-query';
import { NavRail } from '@/common/NavRail';
import { AppTopBar } from '@/common/AppTopBar';
import { BreadcrumbProvider } from '@/contexts/BreadcrumbContext';
import { QueryProvider } from '@/contexts/QueryProvider';
import { getCurrentSession } from '@/auth/auth-guards';
import { Role } from '@/enums/auth';
import { getAnalysisFlags } from '@/lib/server/analysisFlags';
import { connectionQueries } from '@/lib/queries/connections';
import { tagQueries } from '@/lib/queries/tags';
import { zoneQueries } from '@/lib/queries/zones';
import packageJson from '../package.json';
import { THEME_INIT_SCRIPT } from '@/lib/theme';
import './globals.css';

const isLoginOrOauthPath = (pathname: string): boolean =>
	pathname === '/login' ||
	pathname.startsWith('/login/') ||
	pathname === '/invite' ||
	pathname.startsWith('/invite/') ||
	pathname === '/oauth' ||
	pathname.startsWith('/oauth/');

const geistMono = Geist_Mono({
	variable: '--font-geist-mono',
	subsets: ['latin'],
});

export const metadata: Metadata = {
	title: {
		default: 'Auto Ontology — NVIDIA',
		template: 'Auto Ontology - %s',
	},
	description: 'NVIDIA Auto Ontology',
	icons: {
		icon: '/favicon.svg',
	},
};

/**
 * 并行取得共享列表，再将同一份已完成的数据交给服务端和浏览器。
 * 若传递 pending 查询，浏览器可能先收到结果，导致首屏骨架与实际列表不一致。
 * 每个请求使用独立缓存，分区查询仍按当前用户限制可见范围。
 */
const prefetchSharedData = async (userId: string): Promise<DehydratedState> => {
	const queryClient = new QueryClient();
	await Promise.all([
		queryClient.prefetchQuery(tagQueries.vocabulary()),
		queryClient.prefetchQuery(zoneQueries.list(userId)),
		queryClient.prefetchQuery(connectionQueries.list()),
	]);
	return dehydrate(queryClient);
};

export default async function RootLayout({
	children,
}: Readonly<{
	children: React.ReactNode;
}>) {
	const session = await getCurrentSession();
	const locale = resolveLocale((await cookies()).get(LOCALE_COOKIE)?.value);
	const isAdmin = session?.user.role === Role.Admin;
	// Injected at runtime by the Helm chart from the chart version (.Chart.Version).
	// Falls back to the package version where the chart does not set it (local dev).
	const appVersion = process.env.APP_VERSION || packageJson.version;
	const pathname = (await headers()).get('x-auto-ontology-pathname') ?? '';
	const showAppChrome = Boolean(session) && !isLoginOrOauthPath(pathname);
	// Only read where `showAppChrome` holds, which is where there is a session.
	const userId = session?.user.id ?? '';
	// The Analysis page has nothing to show when neither kind of analysis is on.
	const analysisFlags = showAppChrome ? await getAnalysisFlags() : null;
	const showAnalysis = analysisFlags
		? analysisFlags.customAnalysisEnabled || analysisFlags.pqlAnalysisEnabled
		: true;

	return (
		<html
			lang={locale}
			className={`${geistMono.variable} h-full font-sans antialiased`}
			suppressHydrationWarning
		>
			<head>
				<script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
			</head>
			<body className="flex h-full flex-col bg-surface-default text-heading dark:bg-zinc-950">
				<LocaleProvider initialLocale={locale}>
					<QueryProvider>
						<TooltipProvider openDelayDuration={400} skipDelayDuration={0}>
							{showAppChrome ? (
								// Only the signed-in app reads the shared lists; the login
								// and consent screens have no picker to fill and no session
								// to read them with.
								<HydrationBoundary state={await prefetchSharedData(userId)}>
									<BreadcrumbProvider>
										<AppTopBar version={appVersion} />
										<div className="flex min-h-0 flex-1">
											<NavRail
												isAdmin={isAdmin}
												showAnalysis={showAnalysis}
											/>
											<div className="min-w-0 flex-1">{children}</div>
										</div>
									</BreadcrumbProvider>
								</HydrationBoundary>
							) : (
								children
							)}
						</TooltipProvider>
					</QueryProvider>
				</LocaleProvider>
			</body>
		</html>
	);
}
