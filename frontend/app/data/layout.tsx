// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { localizedMetadata } from '@/lib/i18n/server';
import { requireUser } from '@/auth/auth-guards';

export const generateMetadata = () => localizedMetadata('Data');

export default async function DataLayout({ children }: { children: React.ReactNode }) {
	await requireUser();
	return children;
}
