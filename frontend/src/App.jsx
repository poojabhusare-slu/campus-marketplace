import { useCallback, useEffect, useMemo, useState } from 'react'
import { apiAssetUrl, apiRequest } from './api/client'
import './App.css'

const PAGE_SIZE = 12
const categoryArt = {
  Textbooks: '📚',
  Electronics: '🎧',
  Furniture: '🪑',
  Other: '✦',
}

const emptyListingForm = {
  title: '',
  description: '',
  item_condition: 'Good',
  category_id: '',
  price: '',
  quantity: '1',
}

function money(value) {
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 2,
  }).format(Number(value))
}

function formatMessageTime(value) {
  const timestamp = typeof value === 'string' && !value.endsWith('Z') ? `${value}Z` : value
  return new Date(timestamp).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })
}

function ImagePicker({ imageUrl, onSelect }) {
  const [preview, setPreview] = useState(() => imageUrl ? apiAssetUrl(imageUrl) : '')

  useEffect(() => {
    if (!preview.startsWith('blob:')) return undefined
    return () => URL.revokeObjectURL(preview)
  }, [preview])

  function handleChange(event) {
    const file = event.target.files?.[0] || null
    onSelect(file)
    setPreview(file ? URL.createObjectURL(file) : (imageUrl ? apiAssetUrl(imageUrl) : ''))
  }

  return (
    <div className="image-picker">
      <label className="image-picker-label">
        Item photo
        <input type="file" accept="image/jpeg,image/png,image/webp" onChange={handleChange} />
        <span>JPEG, PNG, or WebP. Up to 5 MB.</span>
      </label>
      {preview && <img className="image-picker-preview" src={preview} alt="Selected item preview" />}
    </div>
  )
}

function App() {
  const [items, setItems] = useState([])
  const [categories, setCategories] = useState([])
  const [hasMore, setHasMore] = useState(false)
  const [nextCursor, setNextCursor] = useState(null)
  const [loading, setLoading] = useState(true)
  const [loadingMore, setLoadingMore] = useState(false)
  const [loadError, setLoadError] = useState('')
  const [query, setQuery] = useState('')
  const [activeCategory, setActiveCategory] = useState('All items')
  const [minPrice, setMinPrice] = useState('')
  const [maxPrice, setMaxPrice] = useState('')
  const [currentUser, setCurrentUser] = useState(null)
  const [authOpen, setAuthOpen] = useState(false)
  const [authMode, setAuthMode] = useState('login')
  const [authError, setAuthError] = useState('')
  const [authBusy, setAuthBusy] = useState(false)
  const [listingOpen, setListingOpen] = useState(false)
  const [listingBusy, setListingBusy] = useState(false)
  const [descriptionBusy, setDescriptionBusy] = useState(false)
  const [listingError, setListingError] = useState('')
  const [listingForm, setListingForm] = useState(emptyListingForm)
  const [listingImage, setListingImage] = useState(null)
  const [editingListingId, setEditingListingId] = useState(null)
  const [selectedListing, setSelectedListing] = useState(null)
  const [recommendations, setRecommendations] = useState([])
  const [recommendationsBusy, setRecommendationsBusy] = useState(false)
  const [detailLoading, setDetailLoading] = useState(false)
  const [reservation, setReservation] = useState(null)
  const [checkoutBusy, setCheckoutBusy] = useState(false)
  const [reservationsOpen, setReservationsOpen] = useState(false)
  const [reservations, setReservations] = useState([])
  const [reservationsBusy, setReservationsBusy] = useState(false)
  const [reservationsError, setReservationsError] = useState('')
  const [messageThreads, setMessageThreads] = useState([])
  const [messageThreadsBusy, setMessageThreadsBusy] = useState(false)
  const [messageThreadsError, setMessageThreadsError] = useState('')
  const [activeMessageThread, setActiveMessageThread] = useState(null)
  const [threadMessages, setThreadMessages] = useState([])
  const [threadMessagesBusy, setThreadMessagesBusy] = useState(false)
  const [threadMessagesError, setThreadMessagesError] = useState('')
  const [messageDraft, setMessageDraft] = useState('')
  const [messageSendBusy, setMessageSendBusy] = useState(false)
  const [sellerReservationsOpen, setSellerReservationsOpen] = useState(false)
  const [sellerReservations, setSellerReservations] = useState([])
  const [sellerReservationsBusy, setSellerReservationsBusy] = useState(false)
  const [sellerReservationsError, setSellerReservationsError] = useState('')
  const [sellerReservationsOffset, setSellerReservationsOffset] = useState(0)
  const [sellerReservationsHasMore, setSellerReservationsHasMore] = useState(false)
  const [notice, setNotice] = useState('')
  const [activeView, setActiveView] = useState('browse')
  const [sellerListings, setSellerListings] = useState([])
  const [sellerListingsBusy, setSellerListingsBusy] = useState(false)
  const [sellerListingsError, setSellerListingsError] = useState('')
  const [sellerListingsOffset, setSellerListingsOffset] = useState(0)
  const [sellerListingsHasMore, setSellerListingsHasMore] = useState(false)
  const [savedListings, setSavedListings] = useState([])
  const [savedListingsBusy, setSavedListingsBusy] = useState(false)
  const [savedListingsError, setSavedListingsError] = useState('')

  const loadSellerListings = useCallback(async (offset = 0, append = false) => {
    setSellerListingsBusy(true)
    setSellerListingsError('')
    try {
      const result = await apiRequest(`/seller/listings?limit=${PAGE_SIZE}&offset=${offset}`)
      setSellerListings((previous) => append ? [...previous, ...result.items] : result.items)
      setSellerListingsOffset(offset + result.items.length)
      setSellerListingsHasMore(result.has_more)
    } catch (error) {
      setSellerListingsError(error.message)
    } finally {
      setSellerListingsBusy(false)
    }
  }, [])

  async function openSellerDashboard() {
    setActiveView('seller-listings')
    setSelectedListing(null)
    setReservationsOpen(false)
    await loadSellerListings()
  }

  async function loadSavedListings() {
    setSavedListingsBusy(true)
    setSavedListingsError('')
    try {
      const result = await apiRequest('/saved-listings')
      setSavedListings(result.items)
    } catch (error) {
      setSavedListingsError(error.message)
    } finally {
      setSavedListingsBusy(false)
    }
  }

  async function openSavedListings() {
    setActiveView('saved-listings')
    setSelectedListing(null)
    await loadSavedListings()
  }

  async function toggleSavedListing(listing) {
    if (!currentUser) {
      openLogin()
      setNotice('Sign in to save listings')
      return
    }

    const isSaved = savedListings.some((item) => item.id === listing.id)
    try {
      await apiRequest(`/listings/${listing.id}/save`, { method: isSaved ? 'DELETE' : 'POST' })
      setSavedListings((previous) => isSaved
        ? previous.filter((item) => item.id !== listing.id)
        : [{ ...listing, saved_at: new Date().toISOString() }, ...previous])
      setNotice(isSaved ? 'Listing removed from saved items' : 'Listing saved for later')
    } catch (error) {
      setNotice(error.message)
    }
  }

  const loadListings = useCallback(async (cursor = null, append = false) => {
    if (append) setLoadingMore(true)
    else setLoading(true)
    setLoadError('')

    try {
      const params = new URLSearchParams({ limit: String(PAGE_SIZE) })
      params.set('q', query.trim())
      if (activeCategory !== 'All items') {
        const category = categories.find((item) => item.name === activeCategory)
        if (category) params.set('category_id', String(category.id))
      }
      if (minPrice !== '') params.set('min_price', minPrice)
      if (maxPrice !== '') params.set('max_price', maxPrice)
      if (cursor) params.set('cursor', cursor)
      const result = await apiRequest(`/listings/search?${params.toString()}`)
      setItems((previous) => append ? [...previous, ...result.items] : result.items)
      setNextCursor(result.next_cursor)
      setHasMore(Boolean(result.next_cursor))
    } catch (error) {
      setLoadError(error.message)
    } finally {
      setLoading(false)
      setLoadingMore(false)
    }
  }, [query, activeCategory, categories, minPrice, maxPrice])

  useEffect(() => {
    let active = true

    apiRequest('/categories')
      .then((result) => { if (active) setCategories(result) })
      .catch((error) => { if (active) setLoadError(error.message) })

    const token = localStorage.getItem('campus_marketplace_token')
    if (token) {
      apiRequest('/auth/me')
        .then((profile) => { if (active) setCurrentUser(profile) })
        .catch(() => {
          if (active) {
            localStorage.removeItem('campus_marketplace_token')
            setCurrentUser(null)
          }
        })
    }

    return () => { active = false }
  }, [])

  useEffect(() => {
    const timer = window.setTimeout(() => loadListings(), 180)
    return () => window.clearTimeout(timer)
  }, [loadListings])

  useEffect(() => {
    if (!notice) return undefined
    const timer = window.setTimeout(() => setNotice(''), 3600)
    return () => window.clearTimeout(timer)
  }, [notice])

  const filteredItems = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase()
    return items.filter((item) => {
      const matchesCategory = activeCategory === 'All items'
        || item.category_name === activeCategory
      const matchesMinPrice = minPrice === '' || Number(item.price) >= Number(minPrice)
      const matchesMaxPrice = maxPrice === '' || Number(item.price) <= Number(maxPrice)
      const searchableText = `${item.title} ${item.description} ${item.category_name} ${item.seller_name}`.toLowerCase()
      return matchesCategory && matchesMinPrice && matchesMaxPrice
        && (!normalizedQuery || searchableText.includes(normalizedQuery))
    })
  }, [items, query, activeCategory, minPrice, maxPrice])

  async function loadRecommendations() {
    setRecommendationsBusy(true)
    try {
      const result = await apiRequest('/recommendations')
      setRecommendations(result.items)
    } catch {
      setRecommendations([])
    } finally {
      setRecommendationsBusy(false)
    }
  }

  async function openListing(listingId) {
    setSelectedListing(null)
    setRecommendations([])
    setDetailLoading(true)
    try {
      const listing = await apiRequest(`/listings/${listingId}`)
      setSelectedListing(listing)
      if (currentUser) await loadSavedListings()
      if (currentUser?.role === 'buyer') await loadRecommendations()
    } catch (error) {
      setNotice(error.message)
    } finally {
      setDetailLoading(false)
    }
  }

  function openLogin() {
    setAuthMode('login')
    setAuthError('')
    setAuthOpen(true)
  }

  async function handleAuthSubmit(event) {
    event.preventDefault()
    setAuthBusy(true)
    setAuthError('')
    const formData = new FormData(event.currentTarget)
    const email = String(formData.get('email')).trim().toLowerCase()
    const password = String(formData.get('password'))

    try {
      if (authMode === 'register') {
        await apiRequest('/auth/register', {
          method: 'POST',
          body: JSON.stringify({
            email,
            password,
            name: String(formData.get('name')).trim(),
            role: String(formData.get('role')),
          }),
        })
      }

      const tokenResult = await apiRequest('/auth/token', {
        method: 'POST',
        body: JSON.stringify({ email, password }),
      })
      localStorage.setItem('campus_marketplace_token', tokenResult.access_token)
      const profile = await apiRequest('/auth/me')
      setCurrentUser(profile)
      await loadSavedListings()
      setAuthOpen(false)
      setNotice(`Welcome, ${profile.name.split(' ')[0]}`)
      if (profile.role === 'buyer' && selectedListing) await loadRecommendations()
    } catch (error) {
      setAuthError(error.message)
    } finally {
      setAuthBusy(false)
    }
  }

  function logout() {
    localStorage.removeItem('campus_marketplace_token')
    setCurrentUser(null)
    setRecommendations([])
    setReservation(null)
    setReservationsOpen(false)
    setReservations([])
    setSellerReservationsOpen(false)
    setSellerReservations([])
    setMessageThreads([])
    setActiveMessageThread(null)
    setThreadMessages([])
    setActiveView('browse')
    setSellerListings([])
    setSavedListings([])
    setNotice('You have signed out')
  }

  async function openReservations() {
    setSelectedListing(null)
    setReservationsOpen(true)
    setReservationsBusy(true)
    setReservationsError('')
    try {
      const result = await apiRequest('/reservations/me')
      setReservations(result.items)
    } catch (error) {
      setReservationsError(error.message)
    } finally {
      setReservationsBusy(false)
    }
  }

  async function loadMessageThreads() {
    setMessageThreadsBusy(true)
    setMessageThreadsError('')
    try {
      const result = await apiRequest('/messages/threads')
      setMessageThreads(result.items)
      return result.items
    } catch (error) {
      setMessageThreadsError(error.message)
      return []
    } finally {
      setMessageThreadsBusy(false)
    }
  }

  async function openMessageThread(thread) {
    setActiveMessageThread(thread)
    setActiveView('messages')
    setSelectedListing(null)
    setReservationsOpen(false)
    setSellerReservationsOpen(false)
    setThreadMessagesBusy(true)
    setThreadMessagesError('')
    setThreadMessages([])
    setMessageDraft('')
    setMessageThreads((previous) => previous.map((item) =>
      item.listing_id === thread.listing_id && item.peer_user_id === thread.peer_user_id
        ? { ...item, unread_count: 0 }
        : item))
    try {
      const result = await apiRequest(`/messages/threads/${thread.listing_id}/${thread.peer_user_id}`)
      setThreadMessages(result.items)
    } catch (error) {
      if (error.status === 404) setThreadMessages([])
      else setThreadMessagesError(error.message)
    } finally {
      setThreadMessagesBusy(false)
    }
  }

  async function openMessages() {
    setActiveView('messages')
    const threads = await loadMessageThreads()
    if (threads.length) await openMessageThread(threads[0])
    else {
      setActiveMessageThread(null)
      setThreadMessages([])
    }
  }

  async function messageListingSeller() {
    if (!currentUser) {
      openLogin()
      setNotice('Sign in to message the seller')
      return
    }
    if (currentUser.role !== 'buyer' || !selectedListing) {
      setNotice('Sign in with a buyer account to message the seller')
      return
    }
    await openMessageThread({
      listing_id: selectedListing.id,
      listing_title: selectedListing.title,
      listing_image_url: selectedListing.image_url,
      peer_user_id: selectedListing.seller_id,
      peer_name: selectedListing.seller_name,
      unread_count: 0,
    })
  }

  async function submitMessage(event) {
    event.preventDefault()
    const body = messageDraft.trim()
    if (!body || !activeMessageThread || messageSendBusy) return
    setMessageSendBusy(true)
    setThreadMessagesError('')
    try {
      const message = await apiRequest('/messages', {
        method: 'POST',
        body: JSON.stringify({
          listing_id: activeMessageThread.listing_id,
          recipient_id: activeMessageThread.peer_user_id,
          body,
        }),
      })
      setThreadMessages((previous) => [...previous, message])
      setMessageDraft('')
      await loadMessageThreads()
      setNotice('Message sent')
    } catch (error) {
      setThreadMessagesError(error.message)
    } finally {
      setMessageSendBusy(false)
    }
  }

  async function messageReservationBuyer(item) {
    await openMessageThread({
      listing_id: item.listing_id,
      listing_title: item.title,
      listing_image_url: item.image_url,
      peer_user_id: item.buyer_id,
      peer_name: item.buyer_name,
      unread_count: 0,
    })
  }

  async function openSellerReservations() {
    setSellerReservationsOpen(true)
    await loadSellerReservations()
  }

  async function loadSellerReservations(offset = 0, append = false) {
    setSellerReservationsBusy(true)
    setSellerReservationsError('')
    try {
      const result = await apiRequest(`/seller/reservations?limit=${PAGE_SIZE}&offset=${offset}`)
      setSellerReservations((previous) => append ? [...previous, ...result.items] : result.items)
      setSellerReservationsOffset(offset + result.items.length)
      setSellerReservationsHasMore(result.has_more)
    } catch (error) {
      setSellerReservationsError(error.message)
    } finally {
      setSellerReservationsBusy(false)
    }
  }

  function openNewListing() {
    if (!currentUser) {
      openLogin()
      setNotice('Sign in as a seller to post an item')
      return
    }
    if (currentUser.role !== 'seller') {
      setNotice('This account is set up as a buyer. Sign in with a seller account to post.')
      return
    }
    setEditingListingId(null)
    setListingForm(emptyListingForm)
    setListingImage(null)
    setListingError('')
    setListingOpen(true)
  }

  function openEditListing(listing = selectedListing) {
    if (!listing) return
    setEditingListingId(listing.id)
    setListingForm({
      title: listing.title,
      description: listing.description,
      item_condition: listing.item_condition,
      category_id: String(listing.category_id),
      price: String(listing.price),
      quantity: String(listing.quantity),
    })
    setListingError('')
    setListingImage(null)
    setListingOpen(true)
  }

  function selectListingImage(file) {
    if (file && file.size > 5 * 1024 * 1024) {
      setListingError('Choose an image that is 5 MB or smaller.')
      setListingImage(null)
      return
    }
    setListingImage(file)
    setListingError('')
  }

  async function generateListingDescription() {
    const category = categories.find((item) => String(item.id) === listingForm.category_id)
    if (!listingForm.title.trim() || !category) {
      setListingError('Enter an item title and choose a category before drafting a description.')
      return
    }

    setDescriptionBusy(true)
    setListingError('')
    try {
      const result = await apiRequest('/listings/describe', {
        method: 'POST',
        body: JSON.stringify({
          title: listingForm.title.trim(),
          category: category.name,
          condition: listingForm.item_condition,
        }),
      })
      setListingForm((previous) => ({ ...previous, description: result.description }))
      setNotice(result.used_fallback
        ? 'A starter description is ready. Review and edit it before publishing.'
        : 'AI draft ready. Review and edit it before publishing.')
    } catch (error) {
      setListingError(`Could not prepare a description: ${error.message}`)
    } finally {
      setDescriptionBusy(false)
    }
  }

  async function handleListingSubmit(event) {
    event.preventDefault()
    setListingBusy(true)
    setListingError('')
    const payload = {
      ...listingForm,
      category_id: Number(listingForm.category_id),
      price: Number(listingForm.price),
      quantity: Number(listingForm.quantity),
    }

    let listingWasSaved = false
    try {
      let listingId = editingListingId
      if (editingListingId) {
        await apiRequest(`/listings/${editingListingId}`, {
          method: 'PATCH',
          body: JSON.stringify(payload),
        })
        listingWasSaved = true
        setNotice('Listing updated')
      } else {
        const created = await apiRequest('/listings', {
          method: 'POST',
          body: JSON.stringify(payload),
        })
        listingId = created.listing_id
        listingWasSaved = true
        setEditingListingId(listingId)
        setNotice('Your listing is live')
      }
      if (listingImage) {
        const imageData = new FormData()
        imageData.append('file', listingImage)
        await apiRequest(`/listings/${listingId}/image`, { method: 'POST', body: imageData })
      }
      setListingOpen(false)
      setListingImage(null)
      await loadListings()
      if (activeView === 'seller-listings') await loadSellerListings()
      else if (editingListingId) await openListing(editingListingId)
    } catch (error) {
      setListingError(listingWasSaved
        ? `Listing saved, but the photo could not be uploaded: ${error.message}`
        : error.message)
    } finally {
      setListingBusy(false)
    }
  }

  async function deactivateListing(listing = selectedListing) {
    if (!listing || !window.confirm('Remove this listing from the marketplace?')) return
    try {
      await apiRequest(`/listings/${listing.id}`, { method: 'DELETE' })
      setSelectedListing(null)
      await loadListings()
      if (activeView === 'seller-listings') await loadSellerListings()
      setNotice('Listing removed from the marketplace')
    } catch (error) {
      setNotice(error.message)
    }
  }

  async function reserveSelectedListing() {
    if (!selectedListing) return
    if (!currentUser) {
      openLogin()
      setNotice('Sign in as a buyer to reserve this item')
      return
    }
    if (currentUser.role !== 'buyer') {
      setNotice('This account is set up as a seller. Sign in with a buyer account to reserve.')
      return
    }

    try {
      const result = await apiRequest('/reservations', {
        method: 'POST',
        body: JSON.stringify({ listing_id: selectedListing.id }),
      })
      setReservation({ ...result, listing_id: selectedListing.id })
      setSelectedListing((current) => current && ({
        ...current,
        quantity: Math.max(0, Number(current.quantity) - 1),
      }))
      setNotice('Item reserved for 15 minutes')
      await loadListings()
    } catch (error) {
      if (error.status === 409) {
        setSelectedListing(null)
        setReservation(null)
        await loadListings()
        setNotice(error.message.toLowerCase().includes('already have a reservation')
          ? 'You already have a reservation for this item. Check My reservations for its status.'
          : 'Another buyer got this item first. It is no longer available to reserve.')
      } else {
        setNotice(error.message)
      }
    }
  }

  async function checkoutReservation(reservationToCheckout = reservation) {
    if (!reservationToCheckout) return
    setCheckoutBusy(true)
    try {
      const result = await apiRequest(`/checkout/${reservationToCheckout.reservation_id}`, {
        method: 'POST',
      })
      setReservation((current) => current?.reservation_id === result.reservation_id
        ? { ...current, ...result }
        : current)
      setReservations((current) => current.map((item) => item.reservation_id === result.reservation_id
        ? { ...item, ...result }
        : item))
      setNotice('Reservation confirmed')
    } catch (error) {
      if (error.status === 409) {
        setNotice('This hold has expired or was already processed. Refresh My reservations to see its status.')
        if (reservationsOpen) await openReservations()
      } else {
        setNotice(error.message)
      }
    } finally {
      setCheckoutBusy(false)
    }
  }

  const isOwner = currentUser && selectedListing?.seller_id === currentUser.id
  const selectedReservation = reservation?.listing_id === selectedListing?.id ? reservation : null

  return (
    <div className="app-shell">
      <header className="site-header">
        <a className="brand" href="#top" aria-label="Billiken Market home">
          <span className="brand-mark">B</span>
          <span>billiken<span className="brand-light">market</span></span>
        </a>
        <nav className="main-nav" aria-label="Main navigation">
          <a className="nav-link active" href="#browse">Browse</a>
          <a className="nav-link" href="#how-it-works">How it works</a>
        </nav>
        <div className="header-actions">
          {currentUser?.role === 'seller' && (
            <button className="button button-outline post-button" onClick={openNewListing}>
              <span aria-hidden="true">＋</span> Post an item
            </button>
          )}
          {currentUser ? (
            <div className="account-menu">
              <span className="account-name"><span className="account-dot" />{currentUser.name}</span>
              <button className="text-button" onClick={openSavedListings}>Saved items</button>
              <button className="text-button" onClick={openMessages}>Messages</button>
              {currentUser.role === 'seller' && <button className="text-button" onClick={openSellerDashboard}>My listings</button>}
              {currentUser.role === 'seller' && <button className="text-button" onClick={openSellerReservations}>Reservations</button>}
              {currentUser.role === 'buyer' && <button className="text-button" onClick={openReservations}>My reservations</button>}
              <button className="text-button" onClick={logout}>Sign out</button>
            </div>
          ) : (
            <button className="button button-dark" onClick={openLogin}>Sign in</button>
          )}
        </div>
      </header>

      <main id="top">
        {activeView === 'saved-listings' ? (
          <section className="seller-dashboard saved-dashboard">
            <div className="seller-dashboard-heading">
              <div>
                <span className="eyebrow eyebrow-muted">YOUR SHORTLIST</span>
                <h1>Saved <em>items.</em></h1>
                <p>Keep track of listings you may want to come back to.</p>
              </div>
              <button className="button button-outline" onClick={() => setActiveView('browse')}>Browse items</button>
            </div>
            {savedListingsError && <div className="inline-alert" role="alert">{savedListingsError}</div>}
            {savedListingsBusy && savedListings.length === 0 ? (
              <div className="loading-state"><span className="spinner" /> Loading saved items...</div>
            ) : savedListings.length === 0 ? (
              <div className="empty-state seller-empty">
                <div className="empty-icon">♡</div>
                <h3>No saved items yet</h3>
                <p>Open a listing and choose “Save for later” to keep it here.</p>
                <button className="button button-dark" onClick={() => setActiveView('browse')}>Browse the marketplace</button>
              </div>
            ) : (
              <div className="seller-listing-list">
                {savedListings.map((listing) => (
                  <article className="seller-listing-row saved-listing-row" key={listing.id}>
                    <button className="seller-listing-thumb saved-listing-open" onClick={() => openListing(listing.id)} aria-label={`View ${listing.title}`}>
                      {listing.image_url
                        ? <img src={apiAssetUrl(listing.image_url)} alt="" />
                        : <span>{categoryArt[listing.category_name] || '✦'}</span>}
                    </button>
                    <div className="seller-listing-copy">
                      <span className="seller-listing-kicker">{listing.category_name}</span>
                      <button className="saved-listing-title" onClick={() => openListing(listing.id)}>{listing.title}</button>
                      <p>{listing.quantity} available · Seller: {listing.seller_name}</p>
                    </div>
                    <div className="seller-listing-actions">
                      <strong>{money(listing.price)}</strong>
                      <button className="button button-outline" onClick={() => toggleSavedListing(listing)}>Remove</button>
                    </div>
                  </article>
                ))}
              </div>
            )}
        </section>
        ) : activeView === 'messages' ? (
          <section className="message-center">
            <div className="seller-dashboard-heading">
              <div>
                <span className="eyebrow eyebrow-muted">CAMPUS CONVERSATIONS</span>
                <h1>Messages<em>.</em></h1>
                <p>Coordinate with buyers and sellers about campus pickups.</p>
              </div>
              <button className="button button-outline" onClick={() => setActiveView('browse')}>Browse items</button>
            </div>
            <div className="message-layout">
              <aside className="message-inbox" aria-label="Conversations">
                <div className="message-inbox-heading">Conversations</div>
                {messageThreadsError && <div className="inline-alert" role="alert">{messageThreadsError}</div>}
                {messageThreadsBusy && messageThreads.length === 0 ? (
                  <div className="loading-state"><span className="spinner" /> Loading messages...</div>
                ) : messageThreads.length === 0 ? (
                  <p className="message-inbox-empty">Your conversations will appear here.</p>
                ) : messageThreads.map((thread) => (
                  <button
                    key={`${thread.listing_id}-${thread.peer_user_id}`}
                    className={`message-thread-item ${activeMessageThread?.listing_id === thread.listing_id && activeMessageThread?.peer_user_id === thread.peer_user_id ? 'selected' : ''}`}
                    onClick={() => openMessageThread(thread)}
                  >
                    <span className="message-thread-image">
                      {thread.listing_image_url
                        ? <img src={apiAssetUrl(thread.listing_image_url)} alt="" />
                        : <span>{categoryArt[thread.category_name] || '✦'}</span>}
                    </span>
                    <span className="message-thread-copy">
                      <strong>{thread.peer_name}</strong>
                      <span>{thread.listing_title}</span>
                      <small>{thread.last_message}</small>
                    </span>
                    {Number(thread.unread_count) > 0 && <span className="message-unread-count">{thread.unread_count}</span>}
                  </button>
                ))}
              </aside>
              <section className="message-panel" aria-label="Selected conversation">
                {activeMessageThread ? (
                  <>
                    <header className="message-panel-heading">
                      <div><span>About {activeMessageThread.listing_title}</span><strong>{activeMessageThread.peer_name}</strong></div>
                    </header>
                    {threadMessagesError && <div className="inline-alert" role="alert">{threadMessagesError}</div>}
                    <div className="message-history" role="log" aria-live="polite">
                      {threadMessagesBusy ? (
                        <div className="loading-state"><span className="spinner" /> Loading conversation...</div>
                      ) : threadMessages.length === 0 ? (
                        <p className="message-history-empty">Start the conversation about this listing.</p>
                      ) : threadMessages.map((message) => (
                        <article className={`message-bubble ${message.sender_id === currentUser?.id ? 'mine' : ''}`} key={message.message_id}>
                          <span>{message.sender_id === currentUser?.id ? 'You' : message.sender_name}</span>
                          <p>{message.body}</p>
                          {message.sent_at && <time dateTime={message.sent_at}>{formatMessageTime(message.sent_at)}</time>}
                        </article>
                      ))}
                    </div>
                    <form className="message-compose" onSubmit={submitMessage}>
                      <textarea value={messageDraft} onChange={(event) => setMessageDraft(event.target.value)} rows="2" maxLength="2000" placeholder="Write a message..." aria-label="Write a message" required />
                      <button className="button button-dark" disabled={messageSendBusy || !messageDraft.trim()}>{messageSendBusy ? 'Sending...' : 'Send message'}</button>
                    </form>
                  </>
                ) : (
                  <div className="message-panel-empty"><span>✉</span><h2>Select a conversation</h2><p>Choose a conversation or open a listing to message its seller.</p></div>
                )}
              </section>
            </div>
          </section>
        ) : activeView === 'seller-listings' ? (
          <section className="seller-dashboard">
            <div className="seller-dashboard-heading">
              <div>
                <span className="eyebrow eyebrow-muted">SELLER DASHBOARD</span>
                <h1>My <em>listings.</em></h1>
                <p>Manage the items you have posted to the campus marketplace.</p>
              </div>
              <button className="button button-accent" onClick={openNewListing}>＋ Post an item</button>
            </div>
            {sellerListingsError && <div className="inline-alert" role="alert">{sellerListingsError}</div>}
            {sellerListingsBusy && sellerListings.length === 0 ? (
              <div className="loading-state"><span className="spinner" /> Loading your listings...</div>
            ) : sellerListings.length === 0 ? (
              <div className="empty-state seller-empty">
                <div className="empty-icon">✦</div>
                <h3>Your listings will show up here</h3>
                <p>Post an item to make it available to other students.</p>
                <button className="button button-dark" onClick={openNewListing}>Post your first item</button>
              </div>
            ) : (
              <>
                <div className="seller-listing-list">
                  {sellerListings.map((listing) => (
                    <article className="seller-listing-row" key={listing.id}>
                      <div className="seller-listing-thumb">
                        {listing.image_url
                          ? <img src={apiAssetUrl(listing.image_url)} alt="" />
                          : <span>{categoryArt[listing.category_name] || '✦'}</span>}
                      </div>
                      <div className="seller-listing-copy">
                        <span className="seller-listing-kicker">{listing.category_name}</span>
                        <h2>{listing.title}</h2>
                        <p>{listing.quantity} available · {listing.item_condition}</p>
                        <span className={`seller-listing-status status-${listing.status}`}>
                          {listing.status === 'active' ? 'Active' : listing.status === 'inactive' ? 'Removed' : 'Sold out'}
                        </span>
                      </div>
                      <div className="seller-listing-actions">
                        <strong>{money(listing.price)}</strong>
                        {listing.status === 'active' && (
                          <>
                            <button className="button button-outline" onClick={() => openEditListing(listing)}>Edit</button>
                            <button className="text-button seller-remove" onClick={() => deactivateListing(listing)}>Remove</button>
                          </>
                        )}
                      </div>
                    </article>
                  ))}
                </div>
                {sellerListingsHasMore && (
                  <div className="load-more-wrap">
                    <button className="button button-outline load-more" disabled={sellerListingsBusy}
                      onClick={() => loadSellerListings(sellerListingsOffset, true)}>
                      {sellerListingsBusy ? 'Loading...' : 'Load more listings'}
                    </button>
                  </div>
                )}
              </>
            )}
            <button className="text-button seller-back-link" onClick={() => setActiveView('browse')}>← Back to browsing</button>
          </section>
        ) : (
          <>
        <section className="hero-section">
          <div className="hero-copy">
            <span className="eyebrow"><span className="eyebrow-dot" /> THE SLU COMMUNITY MARKETPLACE</span>
            <h1>Good finds.<br /><em>Close to campus.</em></h1>
            <p>Buy, sell, and pass along the things that make student life a little easier.</p>
            <form className="search-bar" onSubmit={(event) => event.preventDefault()} role="search">
              <span className="search-icon" aria-hidden="true">⌕</span>
              <input
                aria-label="Search listings"
                placeholder="Search textbooks, furniture, electronics..."
                value={query}
                onChange={(event) => setQuery(event.target.value)}
              />
              {query && <button type="button" className="clear-search" onClick={() => setQuery('')}>Clear</button>}
              <button type="submit" className="search-submit" aria-label="Search">→</button>
            </form>
            <div className="hero-note"><span className="shield-icon">✓</span> Made for Billikens, right here in St. Louis</div>
          </div>
          <div className="hero-art" aria-hidden="true">
            <div className="hero-sun" />
            <div className="hero-orbit orbit-one" />
            <div className="hero-orbit orbit-two" />
            <div className="hero-book book-back"><span>ECON<br />2040</span></div>
            <div className="hero-book book-front"><span>THE<br />GOOD<br />STUFF</span><i>✦</i></div>
            <div className="hero-cup">☕</div>
            <div className="art-caption"><span>GOOD THINGS<br />GET PASSED ON</span><b>01 / 04</b></div>
          </div>
          <div className="hero-index">A BETTER WAY TO FIND YOUR NEXT FAVORITE THING <span>↘</span></div>
        </section>

        <section className="market-section" id="browse">
          <div className="section-heading">
            <div>
              <span className="eyebrow eyebrow-muted">THE MARKETPLACE</span>
              <h2>Find your next <em>favorite.</em></h2>
            </div>
            <div className="results-count">{filteredItems.length} {filteredItems.length === 1 ? 'item' : 'items'} shown</div>
          </div>

          <div className="browse-toolbar">
            <div className="category-tabs" role="tablist" aria-label="Filter by category">
              {['All items', ...categories.map((category) => category.name)].map((category) => (
                <button
                  className={`category-tab ${activeCategory === category ? 'selected' : ''}`}
                  key={category}
                  onClick={() => setActiveCategory(category)}
                  role="tab"
                  aria-selected={activeCategory === category}
                >
                  {category === 'All items' ? 'Everything' : category}
                </button>
              ))}
            </div>
            <div className="price-filters" aria-label="Filter by price">
              <label>Min $<input aria-label="Minimum price" type="number" min="0" step="0.01" value={minPrice} onChange={(event) => setMinPrice(event.target.value)} /></label>
              <label>Max $<input aria-label="Maximum price" type="number" min="0" step="0.01" value={maxPrice} onChange={(event) => setMaxPrice(event.target.value)} /></label>
            </div>
            {currentUser?.role === 'seller' && (
              <button className="button button-accent desktop-post" onClick={openNewListing}>＋ Post an item</button>
            )}
          </div>

          {loadError && <div className="inline-alert" role="alert">{loadError}</div>}
          {loading ? (
            <div className="loading-state"><span className="spinner" /> Finding good things...</div>
          ) : filteredItems.length === 0 ? (
            <div className="empty-state">
              <div className="empty-icon">✦</div>
              <h3>{query || activeCategory !== 'All items' || minPrice || maxPrice ? 'No matches just yet' : 'The shelves are waiting'}</h3>
              <p>{query || activeCategory !== 'All items' || minPrice || maxPrice ? 'Try another search or adjust your filters.' : 'New campus finds will show up here as sellers post them.'}</p>
              {(query || activeCategory !== 'All items' || minPrice || maxPrice) && (
                <button className="button button-outline" onClick={() => { setQuery(''); setActiveCategory('All items'); setMinPrice(''); setMaxPrice('') }}>Clear filters</button>
              )}
            </div>
          ) : (
            <div className="listing-grid">
              {filteredItems.map((item, index) => (
                <article className="listing-card" key={item.id} style={{ '--card-delay': `${index * 45}ms` }}>
                  <button className={`card-art art-${item.category_name?.toLowerCase().replace(/\s+/g, '-') || 'other'} ${item.image_url ? 'has-image' : ''}`} onClick={() => openListing(item.id)} aria-label={`View ${item.title}`}>
                    {item.image_url ? <img className="listing-photo" src={apiAssetUrl(item.image_url)} alt={item.title} /> : <>
                      <span className="art-shape shape-a" />
                      <span className="art-shape shape-b" />
                      <span className="item-emoji" aria-hidden="true">{categoryArt[item.category_name] || '✦'}</span>
                    </>}
                    <span className="condition-chip">{item.item_condition}</span>
                    <span className="card-arrow" aria-hidden="true">↗</span>
                  </button>
                  <div className="card-content">
                    <div className="card-kicker"><span>{item.category_name}</span><span className="stock-note">{item.quantity} available</span></div>
                    <button className="card-title" onClick={() => openListing(item.id)}>{item.title}</button>
                    <p className="card-description">{item.description}</p>
                    <div className="card-bottom">
                      <strong className="price">{money(item.price)}</strong>
                      <span className="seller-mini"><span className="seller-avatar">{item.seller_name?.charAt(0) || 'S'}</span>{item.seller_name}</span>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          )}

          {!loading && hasMore && (
            <div className="load-more-wrap">
              <button className="button button-outline load-more" onClick={() => loadListings(nextCursor, true)} disabled={loadingMore}>
                {loadingMore ? 'Loading...' : 'Load more items'} <span aria-hidden="true">↓</span>
              </button>
            </div>
          )}
        </section>

        <section className="how-section" id="how-it-works">
          <div className="how-intro">
            <span className="eyebrow eyebrow-light">SIMPLE BY DESIGN</span>
            <h2>Campus life is<br />better <em>shared.</em></h2>
            <p>Good stuff finds a new home, and your next semester gets a little easier.</p>
          </div>
          <div className="how-steps">
            <div className="how-step"><span className="step-number">01</span><div><h3>Find your thing</h3><p>Browse real listings from the SLU community.</p></div><span className="step-symbol">⌕</span></div>
            <div className="how-step"><span className="step-number">02</span><div><h3>Reserve it</h3><p>Hold an item while you arrange a campus pickup.</p></div><span className="step-symbol">↗</span></div>
            <div className="how-step"><span className="step-number">03</span><div><h3>Pass it on</h3><p>List what you no longer need and make a Billiken's day.</p></div><span className="step-symbol">✳</span></div>
          </div>
        </section>
          </>
        )}
      </main>

      <footer className="site-footer">
        <a className="brand footer-brand" href="#top"><span className="brand-mark">B</span><span>billiken<span className="brand-light">market</span></span></a>
        <span>A little more campus. A lot less waste.</span>
        <span>Made for the SLU community <b>✦</b></span>
      </footer>

      {notice && <div className="toast" role="status">{notice}<button onClick={() => setNotice('')} aria-label="Dismiss">×</button></div>}

      {(authOpen || listingOpen || selectedListing || detailLoading || reservationsOpen || sellerReservationsOpen) && (
        <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) { setAuthOpen(false); setListingOpen(false); setSelectedListing(null); setReservationsOpen(false); setSellerReservationsOpen(false) } }}>
          {authOpen && (
            <section className="modal auth-modal" role="dialog" aria-modal="true" aria-labelledby="auth-title">
              <button className="modal-close" onClick={() => setAuthOpen(false)} aria-label="Close">×</button>
              <span className="eyebrow eyebrow-muted">{authMode === 'login' ? 'WELCOME BACK' : 'JOIN THE COMMUNITY'}</span>
              <h2 id="auth-title">{authMode === 'login' ? 'Good to see you.' : 'Make room for good finds.'}</h2>
              <p className="modal-lede">{authMode === 'login' ? 'Sign in to reserve an item or manage your listings.' : 'Create your Billiken Market account.'}</p>
              <form className="stack-form" onSubmit={handleAuthSubmit}>
                {authMode === 'register' && <label>Your name<input name="name" required minLength="1" maxLength="120" autoComplete="name" /></label>}
                <label>SLU email<input name="email" type="email" required autoComplete="email" placeholder="you@slu.edu" /></label>
                <label>Password<input name="password" type="password" required minLength="8" maxLength="72" autoComplete={authMode === 'login' ? 'current-password' : 'new-password'} /></label>
                {authMode === 'register' && (
                  <label>Account type<select name="role" defaultValue="buyer"><option value="buyer">Buyer</option><option value="seller">Seller</option></select></label>
                )}
                {authError && <div className="form-error" role="alert">{authError}</div>}
                <button className="button button-dark button-full" disabled={authBusy}>{authBusy ? 'Please wait...' : authMode === 'login' ? 'Sign in' : 'Create account'}</button>
              </form>
              <p className="switch-auth">{authMode === 'login' ? 'New to Billiken Market?' : 'Already have an account?'}{' '}
                <button className="text-button" onClick={() => { setAuthMode(authMode === 'login' ? 'register' : 'login'); setAuthError('') }}>{authMode === 'login' ? 'Create an account' : 'Sign in'}</button>
              </p>
            </section>
          )}

          {listingOpen && (
            <section className="modal listing-modal" role="dialog" aria-modal="true" aria-labelledby="listing-form-title">
              <button className="modal-close" onClick={() => setListingOpen(false)} aria-label="Close">×</button>
              <span className="eyebrow eyebrow-muted">SELL ON CAMPUS</span>
              <h2 id="listing-form-title">{editingListingId ? 'Edit your listing' : 'Give it a new home.'}</h2>
              <p className="modal-lede">A few details are all another Billiken needs.</p>
              <form className="stack-form" onSubmit={handleListingSubmit}>
                <label>Item title<input value={listingForm.title} onChange={(event) => setListingForm({ ...listingForm, title: event.target.value })} required minLength="3" maxLength="200" /></label>
                <ImagePicker imageUrl={editingListingId ? selectedListing?.image_url : null} onSelect={selectListingImage} />
                <div className="description-field">
                  <label>Description<textarea value={listingForm.description} onChange={(event) => setListingForm({ ...listingForm, description: event.target.value })} required rows="3" /></label>
                  <button type="button" className="button button-outline description-button" onClick={generateListingDescription} disabled={descriptionBusy || listingBusy}>
                    {descriptionBusy ? 'Drafting...' : 'Draft description'}
                  </button>
                  <span>Drafts from the title, category, and condition. Review before publishing.</span>
                </div>
                <div className="form-row">
                  <label>Category<select value={listingForm.category_id} onChange={(event) => setListingForm({ ...listingForm, category_id: event.target.value })} required>
                    <option value="" disabled>Choose one</option>
                    {categories.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}
                  </select></label>
                  <label>Condition<select value={listingForm.item_condition} onChange={(event) => setListingForm({ ...listingForm, item_condition: event.target.value })} required>
                    {['New', 'Like new', 'Good', 'Fair', 'Well loved'].map((condition) => <option key={condition}>{condition}</option>)}
                  </select></label>
                </div>
                <div className="form-row">
                  <label>Price (USD)<input type="number" value={listingForm.price} onChange={(event) => setListingForm({ ...listingForm, price: event.target.value })} required min="0.01" step="0.01" /></label>
                  <label>Quantity<input type="number" value={listingForm.quantity} onChange={(event) => setListingForm({ ...listingForm, quantity: event.target.value })} required min="1" step="1" /></label>
                </div>
                {listingError && <div className="form-error" role="alert">{listingError}</div>}
                <button className="button button-dark button-full" disabled={listingBusy || categories.length === 0}>
                  {listingBusy ? 'Saving...' : editingListingId ? 'Save changes' : 'Publish listing'}
                </button>
              </form>
            </section>
          )}

          {reservationsOpen && (
            <section className="modal reservations-modal" role="dialog" aria-modal="true" aria-labelledby="reservations-title">
              <button className="modal-close" onClick={() => setReservationsOpen(false)} aria-label="Close reservations">×</button>
              <span className="eyebrow eyebrow-muted">YOUR BUYER ACTIVITY</span>
              <h2 id="reservations-title">My reservations</h2>
              <p className="modal-lede">See your current holds and past reservations.</p>
              {reservationsError && <div className="form-error" role="alert">{reservationsError}</div>}
              {reservationsBusy ? (
                <div className="loading-state"><span className="spinner" /> Loading reservations...</div>
              ) : reservations.length === 0 ? (
                <div className="empty-state reservations-empty">
                  <div className="empty-icon">✦</div>
                  <h3>No reservations yet</h3>
                  <p>Items you reserve will appear here.</p>
                </div>
              ) : (
                <div className="reservation-history-list">
                  {reservations.map((item) => (
                    <article className="reservation-history-item" key={item.reservation_id}>
                      <div className="reservation-history-art">
                        {item.image_url
                          ? <img src={apiAssetUrl(item.image_url)} alt="" />
                          : <span aria-hidden="true">{categoryArt[item.category_name] || '✦'}</span>}
                      </div>
                      <div className="reservation-history-copy">
                        <span className={`reservation-status status-${item.status}`}>{item.status}</span>
                        <h3>{item.title}</h3>
                        <p>{item.category_name} · {money(item.price)} · Seller: {item.seller_name}</p>
                        <span className="reservation-history-note">
                          {item.status === 'pending'
                            ? `Hold expires ${new Date(`${item.expires_at}Z`).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}`
                            : item.status === 'confirmed'
                              ? 'Confirmed. Arrange campus pickup with the seller.'
                              : item.status === 'expired'
                                ? 'The hold expired and the item was returned to the marketplace.'
                                : 'This reservation is no longer active.'}
                        </span>
                      </div>
                      {item.status === 'pending' && (
                        <button className="button button-accent" onClick={() => checkoutReservation(item)} disabled={checkoutBusy}>
                          {checkoutBusy ? 'Confirming...' : 'Confirm pickup'}
                        </button>
                      )}
                    </article>
                  ))}
                </div>
              )}
            </section>
          )}

          {sellerReservationsOpen && (
            <section className="modal reservations-modal" role="dialog" aria-modal="true" aria-labelledby="seller-reservations-title">
              <button className="modal-close" onClick={() => setSellerReservationsOpen(false)} aria-label="Close reservations">×</button>
              <span className="eyebrow eyebrow-muted">SELLER ACTIVITY</span>
              <h2 id="seller-reservations-title">Reservations for my items</h2>
              <p className="modal-lede">See which items are on hold or have a confirmed pickup.</p>
              {sellerReservationsError && <div className="form-error" role="alert">{sellerReservationsError}</div>}
              {sellerReservationsBusy ? (
                <div className="loading-state"><span className="spinner" /> Loading reservations...</div>
              ) : sellerReservations.length === 0 ? (
                <div className="empty-state reservations-empty">
                  <div className="empty-icon">✦</div>
                  <h3>No reservations for your items</h3>
                  <p>Buyer reservations will appear here when someone holds one of your listings.</p>
                </div>
              ) : (
                <>
                  <div className="reservation-history-list">
                    {sellerReservations.map((item) => (
                      <article className="reservation-history-item" key={item.reservation_id}>
                        <div className="reservation-history-art">
                          {item.image_url
                            ? <img src={apiAssetUrl(item.image_url)} alt="" />
                            : <span aria-hidden="true">{categoryArt[item.category_name] || '✦'}</span>}
                        </div>
                        <div className="reservation-history-copy">
                          <span className={`reservation-status status-${item.status}`}>{item.status}</span>
                          <h3>{item.title}</h3>
                          <p>{item.category_name} · {money(item.price)} · Buyer: {item.buyer_name}</p>
                          <span className="reservation-history-note">
                            {item.status === 'pending'
                              ? `Hold expires ${new Date(`${item.expires_at}Z`).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}`
                              : item.status === 'confirmed'
                                ? `Pickup confirmed. Contact ${item.buyer_email} to coordinate.`
                                : item.status === 'expired'
                                  ? 'The hold expired and the item was returned to the marketplace.'
                                  : 'This reservation is no longer active.'}
                          </span>
                        </div>
                        {['pending', 'confirmed'].includes(item.status) && (
                          <button className="button button-outline message-buyer-button" onClick={() => messageReservationBuyer(item)}>Message buyer</button>
                        )}
                      </article>
                    ))}
                  </div>
                  {sellerReservationsHasMore && (
                    <div className="load-more-wrap">
                      <button className="button button-outline load-more" disabled={sellerReservationsBusy}
                        onClick={() => loadSellerReservations(sellerReservationsOffset, true)}>
                        {sellerReservationsBusy ? 'Loading...' : 'Load more reservations'}
                      </button>
                    </div>
                  )}
                </>
              )}
            </section>
          )}

          {(selectedListing || detailLoading) && !authOpen && !listingOpen && (
            <section className="modal detail-modal" role="dialog" aria-modal="true" aria-labelledby="detail-title">
              <button className="modal-close" onClick={() => { setSelectedListing(null); setReservation(null) }} aria-label="Close">×</button>
              {detailLoading || !selectedListing ? <div className="loading-state"><span className="spinner" /> Loading item...</div> : (
                <>
                  <div className={`detail-art art-${selectedListing.category_name?.toLowerCase().replace(/\s+/g, '-') || 'other'} ${selectedListing.image_url ? 'has-image' : ''}`}>
                    {selectedListing.image_url ? <img className="detail-photo" src={apiAssetUrl(selectedListing.image_url)} alt={selectedListing.title} /> : <>
                      <span className="art-shape shape-a" /><span className="art-shape shape-b" />
                      <span className="detail-emoji" aria-hidden="true">{categoryArt[selectedListing.category_name] || '✦'}</span>
                    </>}
                  </div>
                  <div className="detail-content">
                    <div className="card-kicker"><span>{selectedListing.category_name}</span><span>{selectedListing.item_condition}</span></div>
                    <h2 id="detail-title">{selectedListing.title}</h2>
                    <strong className="detail-price">{money(selectedListing.price)}</strong>
                    <p className="detail-description">{selectedListing.description}</p>
                    <div className="detail-seller"><span className="seller-avatar large">{selectedListing.seller_name?.charAt(0) || 'S'}</span><div><b>{selectedListing.seller_name}</b><span>SLU community seller</span></div><span className="detail-stock">{selectedListing.quantity} available</span></div>

                    {(!currentUser || currentUser.role === 'buyer') && !isOwner && (
                      <button className="button button-outline button-full message-seller-button" onClick={messageListingSeller}>
                        {currentUser ? 'Message seller' : 'Sign in to message seller'}
                      </button>
                    )}

                    {selectedReservation && (
                      <div className="reservation-box">
                        <div><span className="reservation-check">✓</span><div><b>{selectedReservation.status === 'confirmed' ? 'Reservation confirmed' : 'Held for you'}</b><span>{selectedReservation.status === 'pending' ? `Until ${new Date(`${selectedReservation.expires_at}Z`).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}` : 'Arrange campus pickup with the seller.'}</span></div></div>
                        {selectedReservation.status === 'pending' && <button className="button button-accent" onClick={() => checkoutReservation()} disabled={checkoutBusy}>{checkoutBusy ? 'Confirming...' : 'Confirm pickup'}</button>}
                      </div>
                    )}

                    {isOwner ? (
                      <div className="detail-actions"><button className="button button-dark" onClick={openEditListing}>Edit listing</button><button className="button button-outline danger-button" onClick={deactivateListing}>Remove listing</button></div>
                    ) : !selectedReservation && currentUser?.role === 'buyer' && (
                      <button className="button button-accent button-full" onClick={reserveSelectedListing}>Reserve this item <span>→</span></button>
                    )}
                    {!isOwner && (
                      <button className="button button-outline button-full saved-toggle" onClick={() => toggleSavedListing(selectedListing)}>
                        {currentUser
                          ? savedListings.some((item) => item.id === selectedListing.id) ? '♥ Saved — remove from saved items' : '♡ Save for later'
                          : 'Sign in to save this item'}
                      </button>
                    )}
                    {!currentUser && <button className="button button-accent button-full" onClick={reserveSelectedListing}>Sign in to reserve <span>→</span></button>}
                    {currentUser?.role === 'seller' && !isOwner && <p className="seller-note">Sign in with a buyer account to reserve an item.</p>}
                    <p className="pickup-note"><span>✦</span> No payment is collected here. Arrange pickup directly on campus.</p>
                    {currentUser?.role === 'buyer' && (
                      <section className="recommendation-section" aria-label="Recommended listings">
                        <div className="recommendation-heading"><h3>Recommended for you</h3><span>Based on items you viewed</span></div>
                        {recommendationsBusy ? <p className="recommendation-empty">Finding similar items...</p> : recommendations.length === 0 ? (
                          <p className="recommendation-empty">View more listings to get personalized picks.</p>
                        ) : (
                          <div className="recommendation-grid">
                            {recommendations.slice(0, 5).map((item) => (
                              <button key={item.id} className="recommendation-card" onClick={() => openListing(item.id)}>
                                <span>{item.category_name}</span><b>{item.title}</b><strong>{money(item.price)}</strong>
                              </button>
                            ))}
                          </div>
                        )}
                      </section>
                    )}
                  </div>
                </>
              )}
            </section>
          )}
        </div>
      )}
    </div>
  )
}

export default App
