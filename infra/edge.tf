# HTTPS without a domain (design §8, T-01): CloudFront's *.cloudfront.net certificate in front of the
# internal ALB through a VPC origin. No caching; Authorization and Origin go through to FastAPI.

resource "aws_cloudfront_vpc_origin" "alb" {
  vpc_origin_endpoint_config {
    name                   = "gtmlab-agent-alb"
    arn                    = aws_lb.agent.arn
    http_port              = 80
    https_port             = 443
    origin_protocol_policy = "http-only"
    origin_ssl_protocols {
      items    = ["TLSv1.2"]
      quantity = 1
    }
  }
}

data "aws_cloudfront_cache_policy" "disabled" {
  name = "Managed-CachingDisabled"
}

data "aws_cloudfront_origin_request_policy" "all_but_host" {
  name = "Managed-AllViewerExceptHostHeader"
}

resource "aws_cloudfront_distribution" "api" {
  enabled         = true
  comment         = "gtmlab agent API"
  price_class     = "PriceClass_All" # includes South America edges
  http_version    = "http2and3"
  is_ipv6_enabled = true

  origin {
    origin_id   = "agent"
    domain_name = aws_lb.agent.dns_name
    vpc_origin_config {
      vpc_origin_id            = aws_cloudfront_vpc_origin.alb.id
      origin_read_timeout      = 60 # SSE pings every <= 15 s keep the stream open
      origin_keepalive_timeout = 60
    }
  }

  default_cache_behavior {
    target_origin_id         = "agent"
    viewer_protocol_policy   = "redirect-to-https"
    allowed_methods          = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
    cached_methods           = ["GET", "HEAD"]
    cache_policy_id          = data.aws_cloudfront_cache_policy.disabled.id
    origin_request_policy_id = data.aws_cloudfront_origin_request_policy.all_but_host.id
    compress                 = false # don't buffer SSE
  }

  restrictions {
    geo_restriction { restriction_type = "none" }
  }

  viewer_certificate {
    cloudfront_default_certificate = true
  }
}
