// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { localizedMetadata } from '@/lib/i18n/server';

export const generateMetadata = () => localizedMetadata('Analytics');

export default function AnalyticsLayout({ children }: { children: React.ReactNode }) {
	return children;
}
