import { useState } from 'react';
import { ReloadOutlined, UserOutlined } from '@ant-design/icons';
import { Button, Card, Descriptions, Modal, Space, Table, message } from 'antd';
import axios from 'axios';
import { useOutletContext } from 'react-router-dom';
import { getCategories } from './api/profile';
import { Borrow, Collect } from './bookdata';
import useReaderList from './member/useReaderList';
import SectionState from './profile/SectionState';
import CategoryCharts from './recommend/CategoryCharts';
import './recommend/Recommendations.css';

export default function UserProfile() {
    const { username } = useOutletContext();
    const { items, failed, retry } = useReaderList(getCategories, username);
    const tags = items?.slice(0, 3).map(item => item.type);

    return (
        <>
            <header className="taste-banner">
                <div className="library-width library-copy">
                    <h1>个性推荐<span aria-hidden="true">薦讀</span></h1>
                    <p>从你的借阅与收藏中，发现下一本好书。</p>
                </div>
            </header>
            <div className="library-width preview-content taste-content">
                <section className="taste-panel" aria-labelledby="taste-title">
                    <header className="taste-heading">
                        <h2 id="taste-title"><UserOutlined aria-hidden="true" />我的阅读画像</h2>
                        {tags?.length > 0 && (
                            <ul className="taste-tags" aria-label="偏好类别">
                                {tags.map(tag => <li className="taste-tone" key={tag}>{tag}</li>)}
                            </ul>
                        )}
                        {items && <button className="preview-action" onClick={retry}>
                            <ReloadOutlined aria-hidden="true" />重新生成
                        </button>}
                    </header>
                    {!items && <SectionState title="阅读画像" failed={failed} retry={retry} />}
                    {items?.length > 0 && <CategoryCharts categories={items} />}
                    {items?.length === 0 && <p>借阅或收藏图书后，即可生成阅读画像。</p>}
                </section>
                {tags?.length > 0 && <UserRecommend tagData={tags} />}
            </div>
        </>
    );
}

function UserRecommend({ tagData }) {
    const [data, setData] = useState([]);
    const [messageApi, contextHolder] = message.useMessage();

    async function generate() {
        try {
            const response = await axios.post('http://127.0.0.1:5000/userrecommend', { tagarray: tagData });
            setData(response.data);
        } catch {
            messageApi.error('推荐加载失败，请重试');
        }
    }

    return(
        <>
            {contextHolder}
            <Card
                title="图书推荐"
                extra={<Button type="primary" onClick={generate}>生成</Button>}
                style={{
                    width: "100%",
                }}
            >
                <p>图书推荐是根据你的借阅和收藏信息，后台生成的你可能喜欢的图书清单</p>
                {data.length === 0 ? <></> : <Table columns={usrcolumns} dataSource={data} locale={{ emptyText: '暂无数据' }} />}
            </Card>
        </>
    )
}

// 修复借阅后页面刷新问题
const usrcolumns = [
    {
        title: '图书名称',
        dataIndex: 'name',
        key: 'name',
    },
    {
        title: '图书作者',
        dataIndex: 'author',
        key: 'author',
    },
    {
        title: '出版社',
        dataIndex: 'publish',
        key: 'publish',
    },
    {
        title: 'ISBN',
        dataIndex: 'isbn',
        key: 'isbn',
    },
    {
        title: '价格',
        dataIndex: 'price',
        key: 'price',
        render: (price) => <p>{price}元</p>
    },
    {
        title: '类别',
        dataIndex: 'type',
        key: 'type',
    },
    {
        title: '操作',
        key: 'action',
        render: (_, record) => (
            <Space size="middle">
                <XDetail data={record} />
                <Borrow data={record} tag={false}/>
                <Collect data={record} />
            </Space>
        )
    },
]

const XDetail = (props) => {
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
    return (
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
                    <Descriptions.Item label="类别">{detail.type}</Descriptions.Item>
                    <Descriptions.Item label="内容简介" span={3}>{detail.intro}</Descriptions.Item>
                    <Descriptions.Item label="出版日期">{detail.pubdate}</Descriptions.Item>
                </Descriptions>
            </Modal>
        </>
    )
}
