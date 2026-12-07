// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { LocalizedText } from '@/common/LocalizedText';
import { useTranslation } from '@/contexts/LocaleContext';
import { Dropdown, TextInput } from '@/common/Input';
import { Text } from '@/common/Text';
import { TextVariant } from '@/enums/text';
import { useState } from 'react';
import { ModalCreateNewItem } from '@/common/modal/ModalCreateNewItem';
import { IconName } from '@/common/icons';
import { Role } from '@/enums/auth';
import type { UpdateUserInput, User } from '@/types/auth';

type EditUserModalProps = {
	user: User;
	roleLockedReason: string | null;
	submitting: boolean;
	error: string | null;
	onClose: () => void;
	onEdit: (input: UpdateUserInput) => void;
};

const ROLE_OPTIONS = [
	{ value: Role.Viewer, label: 'Viewer' },
	{ value: Role.Admin, label: 'Admin' },
];

export const EditUserModal = ({
	user,
	roleLockedReason,
	submitting,
	error,
	onClose,
	onEdit,
}: EditUserModalProps) => {
	const { t: translateUI } = useTranslation();

	const [name, setName] = useState(user.name);
	const [role, setRole] = useState<Role>(user.role);

	return (
		<ModalCreateNewItem
			open
			onClose={onClose}
			error={error}
			icon={IconName.User}
			title={translateUI('Edit User')}
			submitLabel={submitting ? translateUI('Saving…') : translateUI('Save')}
			canSubmit={!submitting && name.trim() !== ''}
			submitting={submitting}
			onSubmit={() => onEdit({ name: name.trim(), role })}
		>
			<Text as="p" variant={TextVariant.Caption}>
				{user.email}
			</Text>

			<label className="block space-y-1.5" htmlFor="edit-user-name">
				<span className="text-sm font-semibold text-heading">
					<LocalizedText message={'Name'} />
				</span>
				<TextInput
					id="edit-user-name"
					type="text"
					required
					autoComplete="off"
					value={name}
					onChange={(event) => setName(event.target.value)}
				/>
			</label>

			<label className="block space-y-1.5" htmlFor="edit-user-role">
				<span className="text-sm font-semibold text-heading">
					<LocalizedText message={'Role'} />
				</span>
				<Dropdown
					id="edit-user-role"
					value={role}
					disabled={roleLockedReason !== null}
					options={ROLE_OPTIONS.map((option) => ({
						...option,
						label: translateUI(option.label),
					}))}
					onChange={setRole}
				/>
			</label>

			{roleLockedReason ? <p className="text-xs text-secondary">{roleLockedReason}</p> : null}
		</ModalCreateNewItem>
	);
};
