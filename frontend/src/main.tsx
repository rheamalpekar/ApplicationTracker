import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

type Values = Record<string, string | string[] | null>;

type Evidence = {
  value: string | string[] | null;
  is_grounded: boolean;
  confidence_label: string;
  evidence_quote: string;
};

type Draft = {
  id: string;
  values: Values;
  fields: Record<string, Evidence>;
  health_score: number;
};

type RecordRow = {
  id: string;
  company: string;
  role: string;
  status: string;
  location: string;
  revision: number;
  requirements: string;
  notes: string;
};

const statuses = [
  'Saved',
  'Applied',
  'Interviewing',
  'Offer',
  'Rejected',
  'Withdrawn',
];

async function api(path: string, method = 'GET', body?: unknown) {
  const response = await fetch('/api' + path, {
    method,
    headers: {
      'Content-Type': 'application/json',
      'X-Ledger-Request': '1',
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });

  const data = await response.json();
  if (!response.ok) {
    throw new Error(
      typeof data.detail === 'string'
        ? data.detail
        : 'Please check your entries.',
    );
  }
  return data;
}

function App() {
  const [signed, setSigned] = useState(false);
  const [register, setRegister] = useState(false);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');

  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [rows, setRows] = useState<RecordRow[]>([]);
  const [text, setText] = useState('');

  const [draft, setDraft] = useState<Draft | null>(null);
  const [values, setValues] = useState<Values>({});
  const [query, setQuery] = useState('');
  const [stage, setStage] = useState('');
  const [editing, setEditing] = useState<RecordRow | null>(null);

  const [resume, setResume] = useState('');
  const [gap, setGap] = useState<unknown>(null);
  const [insights, setInsights] = useState<unknown>(null);
  const [allow, setAllow] = useState(false);

  const load = async () => {
    setRows(await api('/applications'));
    setSigned(true);
  };

  useEffect(() => {
    load().catch(() => undefined);
  }, []);

  async function perform(fn: () => Promise<void>) {
    setBusy(true);
    setError('');
    try {
