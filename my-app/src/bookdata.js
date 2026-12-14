import { Button, Descriptions, Modal, message } from 'antd';
import { useState } from 'react';
import { useOutletContext } from 'react-router-dom';
import { borrowBook, getReaderLoans, setCollection } from './api/books';
import { loanDates } from './member/Loans';
import Catalog from './preview/Catalog';

export function BookList() {
    const { renderActions, username, personal } = useOutletContext();
    return <Catalog renderActions={renderActions} username={username} personal={personal} />;
}

// 信息审核和个性推荐页面仍使用原有操作组件。
const Detail = (props)=>{
    let detail = props.data

    const [isModalOpen, setIsModalOpen] = useState(false);

    const showModal = () => {
        setIsModalOpen(true);
    };
    const handleOk = () => {
        setIsModalOpen(false);
    };
    const handleCancel = () => {
        setIsModalOpen(false);
    };
    return(
        <>
            <Button type="primary" onClick={showModal}>
                详情
            </Button>
            <Modal open={isModalOpen} onOk={handleOk} onCancel={handleCancel} okText="确认" cancelText="取消">
                <Descriptions title="图书详细信息" bordered>
                    <Descriptions.Item label="图书名称" span={2}>{detail.name}</Descriptions.Item>
                    <Descriptions.Item label="图书作者">{detail.author}</Descriptions.Item>
                    <Descriptions.Item label="出版社" span={2}>{detail.publish}</Descriptions.Item>
                    <Descriptions.Item label="ISBN">{detail.isbn}</Descriptions.Item>
                    <Descriptions.Item label="价格" span={2}>{detail.price}元</Descriptions.Item>
                    <Descriptions.Item label="剩余数量">{detail.number}</Descriptions.Item>
                    <Descriptions.Item label="内容简介" span={3}>{detail.intro}</Descriptions.Item>
                    <Descriptions.Item label="出版日期">{detail.pubdate}</Descriptions.Item>
                    <Descriptions.Item label="类别">{detail.type}</Descriptions.Item>
                </Descriptions>
            </Modal>
        </>
    )
}

// 个性推荐沿用单击借阅。提交前检查违约，避免渲染每条推荐时重复请求。
function Borrow({ data }) {
    const [busy, setBusy] = useState(false);
    const [notice, holder] = message.useMessage();

    async function borrow() {
        if (busy) return;
        const username = localStorage.getItem('loggedUser');
        setBusy(true);
        try {
            const { data: records } = await getReaderLoans(username);
            const today = new Date();
            if (records.some(item => Number(item.isreturnbook) === 0 &&
                Math.round((today.getTime() - Number(item.borrowtimestamp)) / 86400000) > 31)) {
                notice.warning('请先归还超期图书并处理相关罚金');
                return;
            }
            await borrowBook({ borrowusr: username, name: data.name, borrownum: 1,
                timestamp: today.getTime(), ...loanDates(today) });
            notice.success('借阅成功！');
        } catch (error) {
            notice.error(error.response?.status === 409 ? '本书已借完' : '借阅结果未确认，请核对借阅列表');
        } finally {
            setBusy(false);
        }
    }

    return <>{holder}<Button loading={busy} disabled={Number(data.number) === 0} onClick={borrow}>借阅</Button></>;
}

function Collect({ data }) {
    const [saved, setSaved] = useState(false);
    const [busy, setBusy] = useState(false);
    const [notice, holder] = message.useMessage();

    async function toggle() {
        setBusy(true);
        try {
            await setCollection(localStorage.getItem('loggedUser'), data.isbn, saved);
            setSaved(!saved);
            notice.info(saved ? '取消成功！' : '收藏成功！');
        } catch {
            notice.error('收藏状态更新失败，请重试');
        } finally {
            setBusy(false);
        }
    }

    return <>{holder}<Button type="primary" ghost loading={busy} onClick={toggle}>
        {saved ? '取消收藏' : '收藏'}
    </Button></>;
}

export { Detail, Borrow, Collect };
