import React, { useState, useEffect } from 'react';
import { Button, Modal, Space, Table, message } from 'antd';
import { Link } from 'react-router-dom';
import { memberApi as axios } from './api/session';

const applyBorrowColumns = [
    { title: '借阅流水', dataIndex: 'loan_id', key: 'loan_id', width: 155, ellipsis: true },
    {
        title: '序号',
        dataIndex: 'id',
        key: 'id',
    },
    {
        title: '图书名称',
        dataIndex: 'name',
        key: 'name',
    },
    {
        title: '借阅人',
        dataIndex: 'borrowusr',
        key: 'borrowusr',
    },
    {
        title: '归还数量',
        dataIndex: 'returnnum',
        key: 'returnnum',
    },
    {
        title: '借阅日期',
        dataIndex: 'borrowdate',
        key: 'borrowdate',
    },
    {
        title: '是否超期',
        dataIndex: 'isoverdue',
        key: 'isoverdue',
        render: (data) => data ? '是' : '否'
    },
    {
        title: '超期天数',
        dataIndex: 'overduedays',
        key: 'overduedays',
        render: (data) => data > 0 ? data : 0
    },
    {
        title: '是否缴纳过罚款',
        dataIndex: 'ispayfine',
        key: 'ispayfine',
        render: (data) => data > 0 ? '是' : '否'
    },
    {
        title: '操作',
        key: 'action',
        render: (_, record) => (
            <Space size="middle">
                <ReturnReview data={record} />
            </Space>
        )
    },
]


function ReturnReview({ data }) {
    const [busy, setBusy] = useState(false);
    const lock = React.useRef(false);
    if (data.issue || !data.loan_id) return <span>待核对 · {data.issue || '未关联流水'}</span>;

    async function review(approve) {
        if (lock.current) return;
        lock.current = true;
        setBusy(true);
        const { id, loan_id, version, borrowusr, name, returnnum } = data;
        try {
            await axios.post(approve ? '/toreturn' : '/denyreturn', { id, loan_id, version, borrowusr, name, returnnum });
            message.success(approve ? '已确认归还，库存已更新' : '申请已驳回，待审册数已恢复');
            setTimeout(() => window.location.reload(), 800);
        } catch (error) {
            message.error(error.response?.data?.msg || '结果未确认，请刷新后核对');
            setBusy(false);
            lock.current = false;
        }
    }
    return <>
        <Button disabled={busy} onClick={() => review(true)} type="primary" ghost>通过</Button>
        <Button disabled={busy} onClick={() => review(false)}>拒绝</Button>
    </>;
}




export function InfoCheck() {
    const [books, setBooks] = useState([]);
    const [returns, setReturns] = useState([]);
    const [loading, setLoading] = useState(true);
    const [selected, select] = useState(null);
    const [busy, setBusy] = useState(false);
    const [failed, setFailed] = useState(false);
    const [revision, refresh] = useState(0);
    useEffect(() => {
        let active = true;
        setLoading(true);
        setFailed(false);
        Promise.all([axios.get('/newbookdata'), axios.get('/usrborrowlistdata')]).then(([pending, loans]) => {
            if (!active) return;
            setBooks(pending.data);
            setReturns(loans.data.filter(r => Number(r.ischecking) === 1));
        }).catch(() => { if (active) setFailed(true); })
            .finally(() => { if (active) setLoading(false); });
        return () => { active = false; };
    }, [revision]);

    async function review(action) {
        if (busy || !selected) return;
        setBusy(true);
        try {
            const { data } = await axios.post('/newbookaction', {
                pending_id: selected.key, name: selected.name, isbn: selected.isbn, action,
            });
            message.success(data.msg);
            setBooks(list => list.filter(b => b.key !== selected.key));
            select(null);
        } catch (err) {
            message.error(err.response?.data?.msg || '审核结果未确认，请刷新后核对');
        } finally { setBusy(false); }
    }

    if (failed) return <p role="alert">审核数据暂时无法加载。 <Button onClick={() => refresh(n => n + 1)}>重试</Button></p>;
    return <>
        <div className="adm-heading"><h2>新书入馆审核</h2><Link className="adm-text" to="/home/bookManage">前往馆藏管理 →</Link></div>
        <Table style={{ margin: '18px 0 32px' }} dataSource={books} loading={loading} scroll={{ x: 680 }}
            locale={{ emptyText: '暂无待审新书' }} pagination={{ hideOnSinglePage: true }}
            columns={[
                { title: '图书名称', dataIndex: 'name' }, { title: '作者', dataIndex: 'author' },
                { title: 'ISBN', dataIndex: 'isbn' }, { title: '可借库存', dataIndex: 'number' },
                { title: '操作', key: 'action', render: (_, row) =>
                    <Button type="link" onClick={() => select(row)}>查看并审核</Button> },
            ]} />
        <h2>归还审核</h2>
        <Table style={{ marginTop: 18 }} columns={applyBorrowColumns} dataSource={returns} loading={loading}
            rowKey="id" scroll={{ x: 1260 }} locale={{ emptyText: '暂无待审归还' }} pagination={{ hideOnSinglePage: true }} />
        {selected && <Modal open title="新书入馆审核" onCancel={() => select(null)} footer={<Space>
            <Button onClick={() => select(null)}>取消</Button>
            <Button disabled={busy} danger onClick={() => review('no')}>驳回</Button>
            <Button type="primary" disabled={busy || !selected.valid_isbn} onClick={() => review('ok')}>通过并入馆</Button>
        </Space>}>
            <div className="catalog-info">
                <div className="catalog-jacket">{selected.preview && <img className="adm-cover" src={selected.preview} alt="待审封面" />}
                    <div><h2>{selected.name}</h2>{selected.author}<small>ISBN {selected.isbn}</small></div></div>
                <p>{[selected.type, selected.publish, selected.pubdate, selected.price && selected.price + ' 元',
                    selected.number + ' 册'].filter(Boolean).join(' · ')}</p>
                <p className="catalog-intro">{selected.intro || '暂无简介'}</p>
                {!selected.valid_isbn && <p role="alert" className="catalog-error">ISBN 校验失败。请核实原书编号，驳回后重新录入。</p>}
            </div>
        </Modal>}
    </>;
}
