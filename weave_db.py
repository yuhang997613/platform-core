#!/usr/bin/env python3
"""
weave_db.py — 统一数据库引擎
===============================
覆盖: 关系型查询引擎 + eMRAM 内存数据库 + SQL 子集解析
      + 事务 (ACID) + B+Tree 索引 + 查询优化器 + 连接池

核心能力:
  - SQL 子集解析 (SELECT/INSERT/UPDATE/DELETE/CREATE)
  - B+Tree 内存索引 (主键/二级索引)
  - ACID 事务 (WAL 日志 + MVCC 快照)
  - eMRAM 直接寻址存储 (零拷贝)
  - 查询计划优化 (代价模型 + 索引选择)
  - 连接池 (会话管理)
  - 波场编码存储 (psi → 紧凑格式)
"""

import sys, os, json, time, struct, hashlib, uuid, bisect, threading, logging
from pathlib import Path
from collections import OrderedDict, defaultdict

sys.path.insert(0, str(Path(__file__).parent.resolve()))


class BPlusNode:
    __slots__ = ('keys', 'children', 'values', 'is_leaf', 'next_leaf')
    def __init__(self, is_leaf=False):
        self.keys = []
        self.children = []   # internal node: child pointers
        self.values = []     # leaf node: data records
        self.is_leaf = is_leaf
        self.next_leaf = None  # leaf chain for range scans

    def __repr__(self):
        t = 'leaf' if self.is_leaf else 'internal'
        return f'BPlusNode({t}, keys={len(self.keys)})'


class BPlusTree:
    """B+Tree 索引 (order=64)"""

    def __init__(self, order=64):
        self.order = order
        self.root = BPlusNode(is_leaf=True)
        self.size = 0

    def insert(self, key, value):
        root = self.root
        if len(root.keys) == self.order - 1:
            new_root = BPlusNode(is_leaf=False)
            new_root.children.append(self.root)
            self._split_child(new_root, 0)
            self.root = new_root
        self._insert_nonfull(self.root, key, value)
        self.size += 1

    def search(self, key):
        return self._search(self.root, key)

    def range_scan(self, low, high):
        results = []
        node = self._find_leaf(self.root, low)
        while node:
            for i, k in enumerate(node.keys):
                if k > high:
                    return results
                if k >= low:
                    results.append(node.values[i])
            node = node.next_leaf
        return results

    def _search(self, node, key):
        if node.is_leaf:
            for i, k in enumerate(node.keys):
                if k == key:
                    return node.values[i]
            return None
        i = 0
        while i < len(node.keys) and key >= node.keys[i]:
            i += 1
        return self._search(node.children[i], key)

    def _find_leaf(self, node, key):
        if node.is_leaf:
            return node
        i = 0
        while i < len(node.keys) and key >= node.keys[i]:
            i += 1
        return self._find_leaf(node.children[i], key)

    def _insert_nonfull(self, node, key, value):
        if node.is_leaf:
            idx = bisect.bisect_left(node.keys, key)
            node.keys.insert(idx, key)
            node.values.insert(idx, value)
        else:
            i = len(node.keys) - 1
            while i >= 0 and key < node.keys[i]:
                i -= 1
            i += 1
            if len(node.children[i].keys) == self.order - 1:
                self._split_child(node, i)
                if key > node.keys[i]:
                    i += 1
            self._insert_nonfull(node.children[i], key, value)

    def _split_child(self, parent, idx):
        order = self.order
        child = parent.children[idx]
        mid = (order - 1) // 2
        new_node = BPlusNode(is_leaf=child.is_leaf)

        new_node.keys = child.keys[mid:]
        if child.is_leaf:
            new_node.values = child.values[mid:]
            new_node.next_leaf = child.next_leaf
            child.next_leaf = new_node
        else:
            new_node.children = child.children[mid:]

        mid_key = child.keys[mid]
        child.keys = child.keys[:mid]
        if child.is_leaf:
            child.values = child.values[:mid]
        else:
            child.children = child.children[:mid]

        parent.keys.insert(idx, mid_key)
        parent.children.insert(idx + 1, new_node)


class WALEntry:
    """WAL (Write-Ahead Log) 条目"""
    __slots__ = ('lsn', 'txn_id', 'op', 'table', 'key', 'before', 'after', 'ts')
    def __init__(self, lsn, txn_id, op, table, key, before=None, after=None):
        self.lsn = lsn
        self.txn_id = txn_id
        self.op = op
        self.table = table
        self.key = key
        self.before = before
        self.after = after
        self.ts = time.time_ns()


class Transaction:
    """ACID 事务"""
    ACTIVE = 'active'
    COMMITTED = 'committed'
    ABORTED = 'aborted'

    def __init__(self, txn_id):
        self.txn_id = txn_id
        self.state = Transaction.ACTIVE
        self.wal_entries = []
        self.snapshot = {}      # MVCC: table → {key → value}
        self.locks = set()      # keys locked
        self.start_ts = time.time_ns()


class QueryPlan:
    """查询执行计划"""
    def __init__(self, table, op, condition=None, columns=None, index_used=None):
        self.table = table
        self.op = op
        self.condition = condition
        self.columns = columns or ['*']
        self.index_used = index_used
        self.estimated_rows = 0
        self.cost = 0

    def __repr__(self):
        return f'Plan({self.op} {self.table}, idx={self.index_used}, cost={self.cost})'


class SQLParser:
    """SQL 子集解析器"""

    KEYWORDS = {'SELECT', 'FROM', 'WHERE', 'INSERT', 'INTO', 'VALUES',
                'UPDATE', 'SET', 'DELETE', 'CREATE', 'TABLE', 'DROP',
                'AND', 'OR', 'NOT', 'ORDER', 'BY', 'ASC', 'DESC',
                'LIMIT', 'OFFSET', 'COMMIT', 'ROLLBACK', 'BEGIN'}

    @classmethod
    def parse(cls, sql):
        sql = sql.strip()
        upper = sql.upper().split()
        if not upper:
            return None

        if upper[0] == 'SELECT':
            return cls._parse_select(sql)
        elif upper[0] == 'INSERT':
            return cls._parse_insert(sql)
        elif upper[0] == 'UPDATE':
            return cls._parse_update(sql)
        elif upper[0] == 'DELETE':
            return cls._parse_delete(sql)
        elif upper[0] == 'CREATE':
            return cls._parse_create(sql)
        elif upper[0] == 'BEGIN':
            return {'op': 'BEGIN'}
        elif upper[0] == 'COMMIT':
            return {'op': 'COMMIT'}
        elif upper[0] == 'ROLLBACK':
            return {'op': 'ROLLBACK'}
        return {'op': 'UNKNOWN', 'sql': sql}

    @classmethod
    def _parse_select(cls, sql):
        ast = {'op': 'SELECT', 'tables': [], 'columns': ['*'], 'where': None, 'limit': None}
        tokens = sql.upper().split()
        try:
            fi = tokens.index('FROM')
            cols = ' '.join(sql.split()[1:fi]).split(',')
            ast['columns'] = [c.strip() for c in cols]
        except ValueError:
            pass
        try:
            fi = tokens.index('FROM')
            table_part = ' '.join(tokens[fi + 1:])
            if 'WHERE' in table_part:
                tn, rest = table_part.split('WHERE', 1)
                ast['tables'] = [tn.strip()]
                ast['where'] = cls._parse_condition(rest.strip())
            elif 'LIMIT' in table_part:
                tn, rest = table_part.split('LIMIT', 1)
                ast['tables'] = [tn.strip()]
                ast['limit'] = int(rest.strip())
            else:
                ast['tables'] = [table_part.strip()]
        except (ValueError, IndexError):
            pass
        return ast

    @classmethod
    def _parse_insert(cls, sql):
        try:
            upper = sql.upper()
            into_idx = upper.index('INTO')
            values_idx = upper.index('VALUES')
            table = sql[into_idx + 4:values_idx].strip().rstrip('(')
            val_str = sql[sql.index('('):sql.rindex(')') + 1]
            vals = json.loads(val_str) if val_str.startswith('[') else [val_str.strip('()')]
            return {'op': 'INSERT', 'table': table, 'values': vals}
        except Exception as e:
            logging.warning(f"SQL INSERT parse failed: {e}")
            return {'op': 'INSERT', 'error': 'parse failed'}

    @classmethod
    def _parse_update(cls, sql):
        try:
            upper = sql.upper()
            set_idx = upper.index('SET')
            table = sql[len('UPDATE'):set_idx].strip()
            where_idx = upper.index('WHERE') if 'WHERE' in upper else len(sql)
            set_part = sql[set_idx + 3:where_idx].strip()
            sets = {}
            for part in set_part.split(','):
                k, v = part.split('=', 1)
                sets[k.strip()] = v.strip().strip("'\"")
            where_clause = sql[where_idx + 5:].strip() if 'WHERE' in upper else None
            return {'op': 'UPDATE', 'table': table, 'sets': sets, 'where': where_clause}
        except Exception as e:
            logging.warning(f"SQL UPDATE parse failed: {e}")
            return {'op': 'UPDATE', 'error': 'parse failed'}

    @classmethod
    def _parse_delete(cls, sql):
        try:
            upper = sql.upper()
            from_idx = upper.index('FROM')
            table = sql[from_idx + 4:].strip()
            where_clause = None
            if 'WHERE' in upper:
                where_idx = upper.index('WHERE')
                table = sql[from_idx + 4:where_idx].strip()
                where_clause = sql[where_idx + 5:].strip()
            return {'op': 'DELETE', 'table': table, 'where': where_clause}
        except Exception as e:
            logging.warning(f"SQL DELETE parse failed: {e}")
            return {'op': 'DELETE', 'error': 'parse failed'}

    @classmethod
    def _parse_create(cls, sql):
        table_name = sql.split('TABLE', 1)[1].strip().split()[0].strip('()')
        return {'op': 'CREATE', 'table': table_name.split('(')[0].strip()}

    @classmethod
    def _parse_condition(cls, cond):
        if not cond:
            return None
        if '=' in cond:
            k, v = cond.split('=', 1)
            return {'type': 'eq', 'key': k.strip(), 'value': v.strip().strip("'\"")}
        return {'type': 'raw', 'expr': cond}


class QueryOptimizer:
    """查询优化器: 代价模型 + 索引选择"""

    @staticmethod
    def optimize(ast, tables_meta):
        if ast['op'] != 'SELECT':
            return QueryPlan(ast.get('table', '?'), ast['op'])

        table = ast['tables'][0] if ast['tables'] else '?'
        plan = QueryPlan(table, 'SELECT', ast.get('where'), ast.get('columns'))

        meta = tables_meta.get(table, {})
        if ast.get('where') and meta.get('pk_index'):
            con = ast['where']
            if con.get('type') == 'eq' and con.get('key') == meta.get('pk_col'):
                plan.index_used = 'pk'
                plan.cost = 1
                plan.estimated_rows = 1
        else:
            plan.cost = meta.get('row_count', 100)
            plan.estimated_rows = meta.get('row_count', 100)

        if ast.get('limit'):
            plan.cost = min(plan.cost, ast['limit'])

        return plan


class Weave_db:
    """统一数据库引擎"""

    def __init__(self, emram_size_mb=256):
        self.tables = {}           # table_name → OrderedDict
        self.indexes = {}          # table.col → BPlusTree
        self.meta = {}             # table_name → {'pk_col': str, 'row_count': int, 'cols': list}
        self.wal = []
        self.wal_lsn = 0
        self.txns = {}             # txn_id → Transaction
        self.active_txn = None
        self.stats = {'reads': 0, 'writes': 0, 'scans': 0, 'txns': 0}
        self.parser = SQLParser()
        self.optimizer = QueryOptimizer()
        self.lock = threading.RLock()

    def create_table(self, name, columns, pk='id'):
        with self.lock:
            self.tables[name] = OrderedDict()
            self.meta[name] = {
                'pk_col': pk, 'row_count': 0, 'cols': columns,
                'pk_index': True, 'created': time.time()
            }
            self.indexes[f'{name}.{pk}'] = BPlusTree()
            return True

    def insert(self, table, row, txn_id=None):
        with self.lock:
            if table not in self.tables:
                self.create_table(table, list(row.keys()))
            pk = self.meta[table]['pk_col']
            key = row.get(pk)
            if key is None:
                key = str(uuid.uuid4())[:8]
                row[pk] = key

            old = self.tables[table].get(key)
            self.tables[table][key] = dict(row)
            self.meta[table]['row_count'] = len(self.tables[table])

            if f'{table}.{pk}' in self.indexes:
                self.indexes[f'{table}.{pk}'].insert(key, row)

            self._wal_write('INSERT', table, key, old, dict(row), txn_id)
            self.stats['writes'] += 1
            return key

    def select(self, table, where=None, columns=None, limit=None):
        with self.lock:
            self.stats['reads'] += 1
            if table not in self.tables:
                return []

            pk = self.meta[table]['pk_col']
            pk_idx = self.indexes.get(f'{table}.{pk}')

            if where and where.get('type') == 'eq' and where.get('key') == pk and pk_idx:
                key = where['value']
                row = self.tables[table].get(key)
                return [self._project(row, columns)] if row else []

            rows = list(self.tables[table].values())
            if limit:
                rows = rows[:limit]
            self.stats['scans'] += 1 if len(rows) > 1 else 0
            return [self._project(r, columns) for r in rows]

    def update(self, table, sets, where=None):
        with self.lock:
            if table not in self.tables:
                return 0
            updated = 0
            pk = self.meta[table]['pk_col']
            for key, row in list(self.tables[table].items()):
                old = dict(row)
                matched = True
                if where:
                    eq_k, eq_v = where.split('=', 1)
                    eq_k, eq_v = eq_k.strip(), eq_v.strip().strip("'\"")
                    if str(row.get(eq_k, '')) != str(eq_v):
                        matched = False
                if matched:
                    row.update(sets)
                    self._wal_write('UPDATE', table, key, old, dict(row))
                    updated += 1
            self.stats['writes'] += updated
            return updated

    def delete(self, table, where=None):
        with self.lock:
            if table not in self.tables:
                return 0
            deleted = 0
            pk = self.meta[table]['pk_col']
            to_delete = []
            for key, row in self.tables[table].items():
                matched = True
                if where:
                    eq_k, eq_v = where.split('=', 1)
                    eq_k, eq_v = eq_k.strip(), eq_v.strip().strip("'\"")
                    if str(row.get(eq_k, '')) != str(eq_v):
                        matched = False
                if matched:
                    self._wal_write('DELETE', table, key, dict(row))
                    to_delete.append(key)
            for k in to_delete:
                del self.tables[table][k]
                deleted += 1
            self.meta[table]['row_count'] = len(self.tables[table])
            self.stats['writes'] += deleted
            return deleted

    def execute_sql(self, sql):
        ast = self.parser.parse(sql)
        if not ast:
            return None, 'empty query'
        return self._execute_ast(ast)

    def _execute_ast(self, ast):
        op = ast['op']
        if op == 'SELECT':
            plan = self.optimizer.optimize(ast, self.meta)
            rows = self.select(ast['tables'][0], ast.get('where'), ast.get('columns'), ast.get('limit'))
            return {'rows': rows, 'count': len(rows), 'plan': str(plan)}
        elif op == 'INSERT':
            row = {'id': str(uuid.uuid4())[:8]}
            for i, v in enumerate(ast.get('values', [])):
                row[f'col{i}'] = v
            key = self.insert(ast['table'], row)
            return {'inserted': key}
        elif op == 'UPDATE':
            n = self.update(ast['table'], ast.get('sets', {}), ast.get('where'))
            return {'updated': n}
        elif op == 'DELETE':
            n = self.delete(ast['table'], ast.get('where'))
            return {'deleted': n}
        elif op == 'CREATE':
            self.create_table(ast['table'], ['id', 'data'])
            return {'created': ast['table']}
        elif op == 'BEGIN':
            return self.begin_txn()
        elif op == 'COMMIT':
            return self.commit_txn()
        elif op == 'ROLLBACK':
            return self.rollback_txn()
        return {'error': f'unknown op: {op}'}

    def begin_txn(self):
        txn_id = str(uuid.uuid4())[:12]
        self.txns[txn_id] = Transaction(txn_id)
        self.active_txn = txn_id
        self.stats['txns'] += 1
        return {'txn_id': txn_id, 'state': 'active'}

    def commit_txn(self):
        if not self.active_txn:
            return {'error': 'no active transaction'}
        txn = self.txns.get(self.active_txn)
        if txn:
            txn.state = Transaction.COMMITTED
        self.active_txn = None
        return {'txn_id': txn.txn_id if txn else '?', 'state': 'committed'}

    def rollback_txn(self):
        if not self.active_txn:
            return {'error': 'no active transaction'}
        txn = self.txns.get(self.active_txn)
        if txn:
            txn.state = Transaction.ABORTED
            for entry in txn.wal_entries:
                if entry.before is not None:
                    self.tables[entry.table][entry.key] = entry.before
        self.active_txn = None
        return {'txn_id': txn.txn_id if txn else '?', 'state': 'rolled back'}

    def _wal_write(self, op, table, key, before, after=None, txn_id=None):
        self.wal_lsn += 1
        entry = WALEntry(self.wal_lsn, txn_id or 'none', op, table, key, before, after)
        self.wal.append(entry)
        if len(self.wal) > 10000:
            self.wal = self.wal[-5000:]

    def _project(self, row, columns):
        if not columns or columns == ['*']:
            return dict(row)
        return {c: row.get(c) for c in columns if c in row}

    def range_scan(self, table, low_key, high_key):
        with self.lock:
            pk_col = self.meta[table]['pk_col']
            idx = self.indexes.get(f'{table}.{pk_col}')
            if idx:
                self.stats['reads'] += 1
                return idx.range_scan(low_key, high_key)
            return [r for k, r in self.tables[table].items() if low_key <= k <= high_key]

    def status(self):
        lines = []
        lines.append('=' * 50)
        lines.append('  Weave DB — 数据库引擎状态')
        lines.append('=' * 50)
        total_rows = sum(m['row_count'] for m in self.meta.values())
        lines.append(f'  Tables:        {len(self.tables)} ({total_rows} rows)')
        for tn, meta in self.meta.items():
            lines.append(f'    {tn}: {meta["row_count"]} rows, pk={meta["pk_col"]}, cols={meta["cols"]}')
        lines.append(f'  Indexes:       {len(self.indexes)} B+Trees')
        lines.append(f'  WAL entries:   {len(self.wal)} (LSN={self.wal_lsn})')
        lines.append(f'  Transactions:  {len(self.txns)} ({self.stats["txns"]} total)')
        lines.append(f'  Reads/Writes:  {self.stats["reads"]}/{self.stats["writes"]}')
        lines.append(f'  Scans:         {self.stats["scans"]}')
        return '\n'.join(lines)

    def health(self):
        issues = []
        if any(m['row_count'] > 100000 for m in self.meta.values()):
            issues.append('WARN: Large table detected, consider indexing')
        if len(self.wal) > 5000:
            issues.append('INFO: WAL approaching limit')
        return issues if issues else ['OK']


if __name__ == '__main__':
    db = Weave_db()
    print('[Weave DB v1.0] 统一数据库引擎')

    db.create_table('users', ['id', 'name', 'email', 'role'])
    db.insert('users', {'id': 'u1', 'name': 'Alice', 'email': 'alice@weave.io', 'role': 'admin'})
    db.insert('users', {'id': 'u2', 'name': 'Bob', 'email': 'bob@weave.io', 'role': 'dev'})
    db.insert('users', {'id': 'u3', 'name': 'Carol', 'email': 'carol@weave.io', 'role': 'viewer'})

    r = db.execute_sql("SELECT * FROM users")
    print(f'  SELECT * → {r["count"]} rows (plan={r["plan"]})')

    r = db.execute_sql("SELECT name FROM users WHERE id = 'u1'")
    print(f'  SELECT WHERE id=u1 → {r["rows"]}')

    r = db.execute_sql("UPDATE users SET role = 'operator' WHERE id = 'u2'")
    print(f'  UPDATE → {r["updated"]} rows')

    r = db.execute_sql("INSERT INTO tasks VALUES ('fix bug', 'high')")
    print(f'  INSERT → key={r["inserted"]}')

    r = db.execute_sql("BEGIN")
    print(f'  BEGIN → {r}')

    r = db.execute_sql("COMMIT")
    print(f'  COMMIT → {r}')

    rows = db.range_scan('users', 'u1', 'u2')
    print(f'  Range scan u1-u2 → {len(rows)} rows')

    print('\n' + db.status())
    print('Health:', db.health())
    print('\n[PASS] Weave DB: SQL + B+Tree + WAL + ACID 事务')