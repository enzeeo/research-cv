import unittest
from paper_sources import paper, approved, venue

class PaperPolicy(unittest.TestCase):
    def test_papers(self):
        for url in ['https://arxiv.org/abs/2003.08934v2','https://huggingface.co/papers/2003.08934',
                    'https://openaccess.thecvf.com/content/CVPR2024/html/Author_Title_CVPR_2024_paper.html',
                    'https://openaccess.thecvf.com/content_ICCV_2019/html/Author_Title_ICCV_2019_paper.html']:
            self.assertEqual(paper(url)[0],url)
        self.assertEqual(paper('https://arxiv.org/pdf/2003.08934.pdf')[0],'https://arxiv.org/abs/2003.08934')

    def test_exclusions(self):
        for url in ['https://arxiv.org.example.net/abs/2003.08934','http://arxiv.org/abs/2003.08934',
                    'https://arxiv.org@other.org/abs/2003.08934','https://arxiv.org/abs/2003.08934?url=other',
                    'https://arxiv.org/abs/2003.08934/../blog','https://arxiv.org/abs/2099.08934',
                    'https://huggingface.co/models/example','https://huggingface.co/papers/trending',
                    'https://huggingface.co/blog/post','https://huggingface.co/papers/2003.08934/discussions',
                    'https://openaccess.thecvf.com/menu','https://example.org/paper.pdf']:
            self.assertIsNone(paper(url),url)

    def test_broker(self):
        row=dict(url='https://arxiv.org/abs/2003.08934',source='arXiv preprint',title='example')
        self.assertEqual(approved([row]),[row])
        self.assertEqual(approved([]),[])
        for change in [dict(source='peer reviewed'),dict(url='https://example.org/abs/2003.08934')]:
            with self.assertRaises(ValueError): approved([dict(row,**change)])
        self.assertIsNone(venue('neural rendering'))
        self.assertEqual(venue('CVPR 2024 neural rendering'),'CVPR2024')

if __name__=='__main__': unittest.main()
