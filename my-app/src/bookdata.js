import { Button, Descriptions, Modal } from 'antd';
import { useState } from 'react';
import { useOutletContext } from 'react-router-dom';
import Catalog from './preview/Catalog';

export function BookList() {
    const { renderActions, username, personal } = useOutletContext();
    return <Catalog renderActions={renderActions} username={username} personal={personal} />;
}

// 信息审核保留原有详情弹窗。
export const Detail = (props)=>{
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
